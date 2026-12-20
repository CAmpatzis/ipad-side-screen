# HomeKit

macOS has no public way for a script to switch HomeKit devices, but the Shortcuts app can, and `shortcuts run` can start a shortcut from the command line. So every scene and light on the screen is backed by a shortcut with a fixed name.

## Names

| What | Shortcut name |
|---|---|
| Scene | `Side <scene name>`, e.g. `Side Good Night` |
| Device on / off | `<base> On` and `<base> Off` |
| Device toggle (one shortcut instead of two) | `<base>` |
| Device state (optional) | `<base> State`, returns `on`, `off` or a brightness 0–100 |

`<base>` is the device's `shortcut` value in `config.json`, or `Side <device name>` if you leave it out. Give devices with the same name in different rooms their own base, for example `Side Bedroom Light` and `Side Hallway Light`.

Tiles whose shortcuts don't exist yet are dimmed. Tap one and the screen tells you which shortcut it needs.

## Making one

1. Open **Shortcuts** on the Mac and press **⌘N**.
2. Name it, for example `Side Desk Lamp On`.
3. Search actions for **Home** and add **Control [your home]**.
4. Click **Scenes and Accessories**, pick the device, set it to **On**, then click **Done**.
5. Press **⌘D** to duplicate it, rename the copy to `… Off` and switch the device to **Off**.

For a scene, pick the scene in step 4 and name the shortcut `Side <scene name>`.

The screen picks up new shortcuts within a minute.

## Device state (optional)

Without a state shortcut the screen remembers what you last tapped. To show the real state, make `<base> State` with **Get the state of [device] → Power State** and end it with that value. The screen checks state shortcuts about every 90 seconds.
