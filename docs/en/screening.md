# Screening and privacy

[Home](../../README.md) · [简体中文](../zh-CN/screening.md)

The bot reviews each newcomer separately in each allowed group or supergroup. A full screening consists of **one profile review and five message reviews**. It does not scan the existing membership, fetch chat history or review later messages unless the member rejoins.

## From join request to message six

| Event | What the bot does |
| --- | --- |
| A user requests admission | Stores an optional bio for later. No model call. If Telegram includes a [join request query](https://core.telegram.org/bots/api#answerchatjoinrequestquery), the bot requests `queue` for human review. |
| A user becomes a member | Starts screening on a `chat_member` transition or a `new_chat_members` service message. A restricted user counts as present when `is_member` is true. |
| Two join notices arrive | Notices for the same member within 120 seconds of the first join share progress. A later join can replace stale progress after a missed departure. |
| The member sends messages 1–5 | Reviews each new message once in order. A duplicate message ID or a message dated before the join is skipped. |
| The member sends message 6 or later | No review and no new model request for that message. |
| The member leaves or becomes an administrator | Clears the member's state. After a recorded departure, even an immediate rejoin starts over. Removing the bot clears the group's state when it receives the removal event. |

A [join request](https://core.telegram.org/bots/api#chatjoinrequest) does not start the count. At admission, the bot prefers the bio returned by [getChat](https://core.telegram.org/bots/api#getchat) for the user's ID. If it is unavailable, the bot uses the same user's request bio from that group when the request is less than a day old. Otherwise it sends `null`. The profile check still runs.

## What counts as a message

- Text, commands, forwards, replies, polls, stickers and supported media all count. A captionless photo counts once. An album with three separate message IDs uses three slots.
- Edited messages, reactions, service notices, private messages, channel posts, bots and messages sent as a chat are excluded. The bot ignores unrecognized message types. See the [content list](../../antispam/evidence.py).
- If the model times out or refuses a review, the message still counts. For example, a failed review of message five ends screening without penalizing the user. Message six never takes its place.

## What reaches the model

The [profile question](../../antispam/providers.py) checks the display name (first and last name together), username and bio once on admission. **An ad in any field can trigger a profile violation before the first post.** This includes offers split across fields. A job title, company name, personal link or scam warning alone is insufficient. Later edits to the profile are outside this check.

Message reviews receive the current message, its number and earlier excerpts from this sender. They omit the profile and its score. A greeting therefore gets the same input whether the bio contains an ad or a hobby. For example, the second post could look like this.

```json
{
  "stage": "message",
  "message_number": 2,
  "previous_messages": [
    {"kind": "text", "text": "Hello!", "forwarded": false}
  ],
  "message": {"kind": "photo", "text": "Is this the right trail?", "forwarded": false}
}
```

The bot extracts text, captions, hidden link targets, inline button labels and URLs, poll questions and options, and selected text from rich messages or media metadata. If the combined text exceeds 5,000 characters, the bot keeps the first 3,000 and last 2,000 separated by an ellipsis.

The bot does not download media, recognize text in images or transcribe audio. `avatar` stays `null`. It omits Telegram account IDs, chat IDs, file IDs and quoted messages as separate fields. A user can still include personal information in their name, bio, message or links. The selected provider receives that content even in log mode.

## What a positive result does

Scores at or above the cutoff trigger the configured action. Profile and message checks have separate rules. **The default configuration only logs both scores.**

| Setting | Allowed actions | Flash 4B default cutoffs |
| --- | --- | --- |
| `PROFILE_ACTION` | `log` or `ban` | 0.90 for logging, 0.98 for banning |
| `SPAM_ACTION` | `log`, `delete` or `ban` | 0.50 for logging, 0.70 for deletion, 0.98 for banning |

- Omitting `PROFILE_ACTION` preserves the old behavior. A profile hit bans the member only when `SPAM_ACTION=ban`. Otherwise it is logged. Telegram profile text cannot be deleted by the bot.
- An explicit `PROFILE_ACTION=ban` can ban on admission even if `SPAM_ACTION=log`. Set both actions to `log` to observe only.
- `PROFILE_THRESHOLD` sets only the join cutoff. An explicit `PROFILE_ACTION` uses the automatic profile cutoff unless you set `PROFILE_THRESHOLD`. With both profile settings omitted, an existing `SPAM_THRESHOLD` still applies to both stages. Other models default to 0.98 for both stages.
- `delete` [removes only the flagged message](https://core.telegram.org/bots/api#deletemessage). Screening continues until the fifth message.

### Example policy for groups that prohibit advertising in profiles

After [checking false positives](evaluation.md), the following configuration enables **immediate bans for flagged profiles** and deletes individual spam messages. It lowers the profile cutoff to 0.95 because short ads and promotional usernames often scored below 0.98 in local Flash tests. First try both actions in log mode with these same cutoffs on your own group.

```dotenv
PROFILE_ACTION=ban
PROFILE_THRESHOLD=0.95
SPAM_ACTION=delete
SPAM_THRESHOLD=0.70
```

**Ban mode can remove the user's message history.** The bot calls [banChatMember](https://core.telegram.org/bots/api#banchatmember) with `revoke_messages=true` and no expiry. Before either destructive action, it calls `getChatMember`. If the user has left or become an administrator or owner, it skips the action and stops screening. A successful ban also ends screening. A failed action is logged and any remaining checks continue.

## What stays on disk

| Data | Retention in [SQLite](../../antispam/store.py) |
| --- | --- |
| Pending request bio | Consumed on join or cleared by cleanup after 24 hours. |
| Message context | Up to four earlier excerpts of at most 512 characters each. Cleared on completion or at the first cleanup after 24 hours from joining. |
| Group ID, user ID, join time and seen message IDs | Progress survives restarts and the 24-hour context limit. An inactive member who never reaches five messages can retain a progress record until a membership change. |
| Completed review | The bot clears the excerpts and message IDs. Cleanup removes the remaining duplicate marker once the join is more than 120 seconds old. |

After the join review, the bot keeps no bio in the active watch. On startup it clears cached bios from earlier versions while retaining message progress.

Cleanup runs at startup and roughly once a minute between polling batches. A busy or stopped bot may clean up later. Local cleanup does not remove copies from logs, backups, SQLite journals or the provider. See [operations](operations.md) for storage and log handling.

---

[Setup and configuration](setup.md) · [Decision providers](providers.md) · [Model evaluation](evaluation.md) · [Operations and troubleshooting](operations.md)
