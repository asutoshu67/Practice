# Samsung TV Helper for Claude Desktop

Lets Claude find your Samsung TV on your home Wi-Fi, list its apps, walk you through
removing the ones you don't use, help free up space, and (on Frame TVs) change the
Art Mode backgrounds. You just chat, for example: *"Find my TV and help me clean it up."*

## What it can and can't do

Samsung TVs (Tizen) only let outside programs do some things, so here's the honest picture:

| Feature | How it works |
|---|---|
| Find the TV on Wi-Fi | ✅ Automatic |
| See the model and year | ✅ Automatic |
| Press remote buttons, open apps | ✅ Automatic |
| List installed apps | ✅ Most TVs (some 2016–2019 models don't share the list) |
| Delete apps | 🟡 Claude opens the right screen and guides you; **you confirm each deletion on the TV** |
| Free up space / speed up | 🟡 Guided steps matched to your TV's year |
| Your own backgrounds | ✅ Frame TVs (Art Mode) · 🟡 QLED Ambient Mode (you pick the style) |
| Live wallpapers / custom themes | ❌ Samsung TVs don't support these |

Safety: Claude can't press Power or factory-reset buttons, and it never deletes anything by itself.

## Setup on your Mac (about 10 minutes)

1. **Install uv** (a tool that runs Python programs). Open the **Terminal** app and paste:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
   Close and reopen Terminal afterwards.

2. **Download this repo:**
   ```bash
   cd ~ && git clone https://github.com/asutoshu67/practice.git
   ```
   (If it asks you to install developer tools, click Install, then run the command again.)

3. **Check it runs:**
   ```bash
   cd ~/practice/samsung-tv-helper && uv run --extra test pytest -q
   ```
   You should see `18 passed`.

4. **Find two paths you'll need:**
   ```bash
   which uv
   echo ~/practice/samsung-tv-helper
   ```

5. **Add it to Claude Desktop:** open Claude Desktop → **Settings → Developer → Edit Config**.
   This opens `claude_desktop_config.json`. Put this in it, replacing the two paths with
   the ones from step 4 (if the file already has an `mcpServers` section, add the
   `samsung-tv` part inside it):
   ```json
   {
     "mcpServers": {
       "samsung-tv": {
         "command": "/Users/YOUR-NAME/.local/bin/uv",
         "args": ["--directory", "/Users/YOUR-NAME/practice/samsung-tv-helper", "run", "samsung-tv-helper"]
       }
     }
   }
   ```

6. **Restart Claude Desktop** (quit it fully with ⌘Q, then reopen it).

7. **Allow local network access:** the first time Claude looks for the TV, macOS may ask
   to let Claude find devices on your local network. Click **Allow**. If you missed it,
   go to **System Settings → Privacy & Security → Local Network** and turn Claude on.

## Using it

Turn the TV on, then in Claude Desktop say something like:

- "Find my Samsung TV and pair with it." → Accept the **Allow** popup on the TV with your remote.
- "What apps are on my TV?"
- "Help me remove the apps I don't use."
- "My TV is slow, how do I free up space?"
- "What backgrounds can my TV show?"
- "Put ~/Pictures/beach.jpg on my TV" (Frame TVs only)

Claude can't see your TV screen, so when it's moving through menus it will ask what you see.

## Troubleshooting

- **TV not found:** the TV must be on (not standby) and on the same Wi-Fi as the Mac.
  You can give Claude the IP directly: on the TV, go to *Settings → General → Network →
  Network Status → IP Settings*.
- **Pairing fails / you pressed Deny:** on the TV go to *Settings → General → External
  Device Manager → Device Connect Manager → Device List* and allow "Claude TV Helper".
- **Tools don't show up in Claude:** check the paths in the config file, and that you fully
  restarted Claude Desktop.

The paired TV is remembered in `~/.samsung-tv-helper/`. Delete that folder to forget it.

## For developers

- `src/samsung_tv_helper/discovery.py`: finds TVs (SSDP, then a subnet scan of port 8001)
- `src/samsung_tv_helper/tv.py`: pairing and remote control (uses [samsungtvws](https://github.com/xchwarze/samsung-tv-ws-api))
- `src/samsung_tv_helper/guides.py`: year-specific cleanup and app-removal steps
- `src/samsung_tv_helper/server.py`: the MCP tools Claude sees

Run tests: `uv run --extra test pytest -q`
