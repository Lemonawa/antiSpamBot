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

A join review includes only `stage` and `profile`. Later reviews use the sender's current name and username, any retained bio, recent excerpts from this member and the current message. Here is a synthetic example before the provider adapter formats it.

```json
{
  "stage": "message",
  "profile": {
    "first_name": "Alex",
    "last_name": null,
    "username": "alex_example",
    "bio": null,
    "avatar": null
  },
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

The [shared question](../../antispam/providers.py) asks whether the profile or current message is spam. Previous messages help detect a pitch split across several posts. A score at or above the applicable threshold counts as spam. Each review log includes the threshold used.

With `SPAM_THRESHOLD` unset, the [Perplexity preset](providers.md) uses these defaults for `pplx-decider-flash-v1.3`.

| Mode | Profile | Message |
| --- | --- | --- |
| `log` | 0.98 | 0.50 |
| `delete` | 0.98 | 0.70 |
| `ban` | 0.98 | 0.98 |

All other models use 0.98 for both stages. Setting `SPAM_THRESHOLD` explicitly overrides **both stages in every mode**, including bans. Clear a trial override before switching modes.

The lower Flash thresholds come from a local evaluation of individual Chinese messages. A cutoff of 0.98 missed many promotions, especially short ones. Profile checks, multi-message context and the hosted API still need [validation on your group](evaluation.md). Check false positives before enabling automatic actions.

| `SPAM_ACTION` | Flagged profile | Flagged message |
| --- | --- | --- |
| `log` | Log the score | Log the score |
| `delete` | Log the score | [Delete only that message](https://core.telegram.org/bots/api#deletemessage). Continue until the fifth message. |
| `ban` | Ban the member | Ban the member |

**Ban mode can remove the user's message history.** The bot calls [banChatMember](https://core.telegram.org/bots/api#banchatmember) with `revoke_messages=true` and no expiry. Before either destructive action, it calls `getChatMember`. If the user has left or become an administrator or owner, it skips the action and stops screening. A successful ban also ends screening. A failed action is logged and any remaining checks continue.

## What stays on disk

| Data | Retention in [SQLite](../../antispam/store.py) |
| --- | --- |
| Pending request bio | Consumed on join or cleared by cleanup after 24 hours. |
| Active bio and context | Up to four earlier excerpts of at most 512 characters each. Cleared on completion or at the first cleanup after 24 hours from joining. |
| Group ID, user ID, join time and seen message IDs | Progress survives restarts and the 24-hour context limit. An inactive member who never reaches five messages can retain a progress record until a membership change. |
| Completed review | The bot clears the bio, excerpts and message IDs. Cleanup removes the remaining duplicate marker once the join is more than 120 seconds old. |

Cleanup runs at startup and roughly once a minute between polling batches. A busy or stopped bot may clean up later. Local cleanup does not remove copies from logs, backups, SQLite journals or the provider. See [operations](operations.md) for storage and log handling.

---

[Setup and configuration](setup.md) · [Decision providers](providers.md) · [Model evaluation](evaluation.md) · [Operations and troubleshooting](operations.md)
