# Team chat under emails

Team chat attaches a private discussion to a conversation, in the spirit of Spark's
Shared Threads. Open a message, scroll under the email, and start a chat with the
people you work with. The sender and anyone you did not invite never see it.

## Start a chat

1. Open a conversation.
2. Under the email, choose **Start team chat** (or **Actions → Start team chat**,
   or press **⌘⇧D** / **Ctrl+Shift+D** while reading).
3. Pick teammates from your team list, or add someone by email address.
4. Choose **Start chat**.

The first comment composes immediately. Comments, mentions and the people in the
chat are saved with your account, so they are there the next time you open the
thread.

## Commenting and mentions

- Type a comment and press **Return** to post it. **Shift+Return** starts a new line.
- Type **@** to mention a teammate in the chat. Keep typing to filter, use the
  arrow keys to choose, and press **Return** or **Tab** to insert the mention.
- **Esc** leaves the composer without posting.
- Comments are capped at 4,000 characters each.

## Who is in the conversation

- **Add people** opens the member picker again. Toggle people on or off and choose
  **Save people**. The chat needs at least one teammate.
- Removing someone removes them from the list of people who can see the chat; their
  existing comments stay with the conversation.
- The **Private** badge and the footer remind you that these comments never leave
  the chat.

## Finding shared threads

Conversations with a team chat show a small team badge with the comment count in
the message list. The demo account includes a shared thread on **Re: Studio visit**
so you can try it without connecting an account.

## How comments are stored

Unlike Spark, Bloodmail does not upload comments to a team server. Team chats are
stored locally in the encrypted account preferences on this device (account
scoped, so switching accounts does not mix discussions). Teammates can be named
and mentioned, but they do not receive comments on their own computers until a
shared sync service is connected. This keeps the same local-first privacy model
as the rest of Bloodmail: nothing about the discussion is sent to the mail
provider or to the sender.
