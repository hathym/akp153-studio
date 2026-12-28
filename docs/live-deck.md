# Live Deck · 1.8.1

Open the **Live Deck** bell beside **Find keys**. Live Deck uses your virtual and physical keys for temporary alerts, progress, choices and dashboards. Studio restores the current profile when the queue empties.

The bell opens **Inbox**. Select **Take the walkthrough** when the inbox is empty to practice, or use the help icon in Live Deck or **Settings → Live Deck → Walkthrough** at any time. **Try in simulator** uses the preview keys. **Send sample to deck** displays a build alert on the virtual deck and any connected hardware. Check responses under **Recent activity**.

## Simulators

Open the bell and choose **Simulators**. Pick a mode from the **Simulator** menu. The preview has 18 interactive tiles and works without physical hardware.

| Simulator | What to try |
| --- | --- |
| Notification | Enter a message, add optional choices, then respond or dismiss it on the preview. |
| Webhook | Edit or load sample JSON and send it through Studio’s webhook request handler. The response shows the HTTP status, returned ID or validation error. Answer on the preview, then send the prefilled ID to retrieve the result. |
| Progress | Run a display from 0 to 100%, pause it and resume it. |
| Agent approval | Choose Approve or Decline in the preview and see what the agent would receive. |

These exercises use an isolated preview. They leave the live inbox, connected deck and integration tokens untouched.

## Canvas

Open **Canvas** from the bell or **Settings → Live Deck → Open Canvas editor**.

1. Set a title, accent and background. Choose a centered or top panel row and a wave, pulse or static background.
2. Select either tile of a panel, then choose Clock, Timer, Counter, CPU or RAM in the inspector. Use the bottom row to test subtract, add, pause, reset or exit in the preview.
3. Use **Save preset** to keep a dashboard. Load it from the **Preset** menu, edit it and choose **Save changes**. Open **Preset actions** to duplicate or delete a saved preset.
4. To draft a dashboard with AI, configure your provider under **Settings → AI / LLM**, choose **Draft with AI**, and review the generated preview.
5. Choose **Start on deck** to make the current draft active on the deck. Close the dialog to use the main virtual deck. New dashboards replace the previous dashboard. Alerts interrupt the dashboard and it returns when they’re handled.

Presets persist after restart. Preview actions and AI drafts stay in the editor until you save or start them. The active dashboard timer continues during alerts unless paused. Reset clears the timer and counter.

## Connections

Open **Settings → Live Deck** and choose **MCP** or **Webhook**. Create a token and copy it while it is displayed. The endpoint shown includes Studio’s active address and port. Integrations accept connections from the computer running Studio.

- Each integration has its own persistent bearer token. Studio stores one-way verifiers in its private Live Deck settings file. The raw token appears only when issued. Keep it in the client’s secret store or environment.
- Under **Token and permissions**, **Regenerate token** replaces the old token immediately and retains that integration’s permissions. **Revoke** disables the integration. Both close its pending displays.
- Set permissions for **Notifications**, **Progress** and **Choices** independently. Turning a permission off closes displays that require it. Client tools can still look up completed results and clear their own displays.
- The LAN companion and configuration exports have no access to the tokens. The queue, history, and last authenticated request indicators reset when Studio restarts.

### MCP agent

1. Enable MCP by creating a token. **Choices** is off by default. Enable it when you want agents to ask questions and read your answers.
2. Under **Client setup**, choose Codex, Claude Code, VS Code or Other clients. Copy the configuration and expand **Configuration and setup instructions**.
3. Select **Test MCP connection**. It reports authentication, initialization, tool discovery and notification delivery individually. Studio tests the recently issued MCP token if it is still visible. To check a token your client is using, paste it into the optional test field. Otherwise the test uses a temporary credential and your current permissions.
4. Reload or reconnect the client after changing permissions so it discovers the updated tools. Use the client’s server list or **Refresh status** in Studio to confirm it has connected.

| Client | Configuration | Token source |
| --- | --- | --- |
| Codex | Add the generated server table to the global or project `config.toml`. | `AKP_MCP_TOKEN` in the client environment. [Official Codex setup](https://learn.chatgpt.com/docs/extend/mcp) |
| Claude Code | Add the generated `akp153-live` server to your project’s `.mcp.json` and approve it if prompted. | `AKP_MCP_TOKEN` in the client environment. [Official Claude Code setup](https://code.claude.com/docs/en/mcp) |
| VS Code | Merge the server and input entries into `.vscode/mcp.json`, then start the server from the Command Palette. | VS Code’s masked token prompt. [Official VS Code setup](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) |
| Other clients | Choose Streamable HTTP and enter the displayed address. | Authorization header containing `Bearer <MCP token>`. [MCP Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) |

Try this instruction after connecting and enabling **Choices**.

> Show build progress at 10% using deck.set_progress. Keep the returned id. Ask me to choose Fast or Full with deck.ask_user. Report my choice, update the original progress to 100%, then remove it with deck.restore_layout. Stop if I dismiss the question or it expires.

| Tool | Arguments |
| --- | --- |
| `deck.show_notification` | title, optional ttl and priority |
| `deck.set_progress` | title, progress, optional id to update, ttl and priority |
| `deck.update_widget` | id, title, optional progress, ttl and priority |
| `deck.ask_user` | title, choices, optional ttl and priority. Waits for the response. |
| `deck.show_choices` | title, choices, optional ttl and priority. Returns immediately. |
| `deck.result` | id returned by the tool |
| `deck.restore_layout` | optional id. Omit to remove all MCP displays. |

Use `deck.show_choices` and poll `deck.result` if the client has a short request timeout. Only an explicit `answered` status contains a choice. A deck choice goes back to the integration. Keep the client’s own approval flow for commands and other agent actions.

### Local webhook

Create the separate webhook token and set the environment variable `AKP_WEBHOOK_TOKEN`. Set `AKP_WEBHOOK_URL` to the URL shown in Settings if Studio uses a different address or port.

```python
import json
import os
import time
from urllib.request import Request, urlopen

url = os.getenv("AKP_WEBHOOK_URL", "http://127.0.0.1:8765/api/live/webhook")

def post(**data):
    req = Request(url, data=json.dumps(data).encode(), headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["AKP_WEBHOOK_TOKEN"],
    })
    with urlopen(req, timeout=5) as response:
        return json.load(response)

item = post(title="Build finished", choices=["Review", "Later"], priority=2, ttl=30)
while item["status"] == "pending":
    time.sleep(1)
    item = post(id=item["id"])
print(item["status"], item.get("answer"))
```

Omit choices for a simple alert. Send title and progress to display a percentage. Include the same ID, title and updated progress to refresh it.

### Studio Python action

```python
uid = notify_deck("Start recording?", ["Start", "Cancel"], ttl=30)
print(uid)
# Use notification_result(uid) to check the answer later.
```

## Delivery and limits

Up to 20 items share the deck, including Canvas. Priority ranges from 0 to 2 and defaults to 1. At equal priority questions come first, then other messages in arrival order. Canvas sits below notifications. A display expires after 60 seconds by default. Set ttl from 1 to 3600 seconds, including queue time. Updating a display resets its lifetime. Keep titles within 80 characters and use up to four distinct choices of 10 characters each.

Temporary displays intercept normal key actions. Dismiss on the fifth bottom key. Studio restores the current profile when the queue empties. The last 50 completed items are available until cleared or Studio exits. Clearing history also removes those results from polling.
