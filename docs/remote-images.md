# Remote images and tracking pixels

To see newsletter photos and logos while skipping likely trackers, go to **Settings → Privacy**. Leave **Load remote images** on and turn on **Block likely tracking pixels**. These choices apply to the current account on this device.

## Choose what loads

| Goal | Load remote images | Block likely tracking pixels |
| --- | --- | --- |
| Load ordinary images but skip likely trackers | On | On |
| Block all remote images until you ask | Off | On |
| Load eligible images without the extra filter (default) | On | Off |
| Ask first, then load eligible images without the extra filter | Off | Off |

Turning off **Load remote images** stops all automatic image requests to senders’ servers, including for messages you opened before. It doesn't remove pictures embedded in a message. Your existing auto-load choice stays the same after an update.

## Show images for one message

1. Open the message. If remote images need your permission, select **Show images**.
2. Choose **Load images** to contact the image hosts, or cancel to keep the pictures hidden.
3. Leave the message to end that permission. Your settings don’t change.

Likely spam, messages in Spam and other suspicious mail still require confirmation even when automatic loading is on. **Show images** respects the tracking filter. If the filter leaves nothing to fetch, there's no button.

## What the filter can and cannot do

A tracking pixel is a remote picture that tells its host when someone requests it. For example, a newsletter may include a separate image at an address unique to you. Bloodmail looks for signs of tracking in the message markup and image address **before** making a request. It doesn't download a picture to check its size. The reader already discards some hidden or tiny images and Bloodmail's own open-tracking images, even with the extra filter off.

**A normal-looking photo can also identify you.** Its URL can be unique to your copy of the email. The host can see your IP address and the time of the request. If you don’t want to contact image hosts, turn off **Load remote images** and don’t use **Show images**. A change can’t undo requests already made.

If a legitimate picture is missing, a filter match is one possible cause. For a message you trust, leave **Load remote images** off, turn off **Block likely tracking pixels**, reopen the message and confirm **Show images**. Turn the filter back on afterward. Unsupported formats, size limits and unsafe destinations can also prevent loading.

Remote images must use HTTPS. Bloodmail doesn't send account credentials, cookies or a referrer to the image host, follow redirects or allow private network destinations. The reader releases downloaded images when you leave the message. The [offline cache](sync-and-reading.md) can hold the original message, not a reusable grant to contact its image hosts.

## Related settings

- **Embedded pictures** travel with the message. A `cid:` reference points to an attached part, which Bloodmail may retrieve from your mail provider rather than a sender’s image server.
- **Open tracking** controls tracking images in [mail you send](integrations.md#sent-mail-and-receipts). It does not control pictures in incoming mail.
- **Public sender photos** and **Company logos** control [avatar lookups](profile-photos.md) outside the message body.
