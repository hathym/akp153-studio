# Live Deck · 1.8.0

Click the **bell** beside Find keys. In **Inbox**, click **Try a notification**, then choose **Review** on the deck or in Studio. The answer appears in history. This demo records a choice without opening another app.

## Canvas

Choose **Canvas**, set a title, accent and three panels, then **Start dashboard**. Alternatively, describe the dashboard to your configured AI provider and review the generated settings before starting. The generator chooses from Clock, CPU, RAM, Counter and Timer. It cannot run code.

Close the dialog to see the animated deck. The bottom row subtracts one, adds one, pauses or resumes the timer and animation, resets the counter and timer, or exits. Clock and system readings stay live. The timer continues during alerts unless paused. New dashboards replace the previous dashboard.

## Connections

Under **Connections**, enable the integration you want and copy its session token immediately. Each integration has its own token. Use the local URL shown there, adjusting the default port below if needed. Revoking access removes that integration's pending items. Restarting Studio clears both tokens, all displays and history. The LAN companion cannot answer prompts or view temporary displays.

### MCP agent

Enable **MCP server** and optionally **Allow agents to ask questions** before connecting. For a Streamable HTTP client, set the URL to `http://127.0.0.1:8765/api/live/mcp` and the Authorization header to `Bearer <session token>`. Refresh tool discovery after changing permissions. Clients sharing the token share one queue and can remove each other's MCP displays.

Try this agent instruction after connecting.

> Show build progress at 10% using deck.set_progress. Keep the returned id. Ask me to choose Fast or Full with deck.ask_user. Report my choice, update the original progress to 100%, then remove it with deck.restore_layout. Stop if I dismiss the question or it expires.

| Tool | Arguments |
| --- | --- |
| `deck.show_notification` | title |
| `deck.set_progress` | title, progress (0–100), optional id to update |
| `deck.update_widget` | id, title, optional progress |
| `deck.ask_user` | title, choices. Waits for the response |
| `deck.show_choices` | title, choices. Returns immediately |
| `deck.result` | id returned by the tool |
| `deck.restore_layout` | optional id. Omit to remove all MCP displays |

Use show_choices and poll result if the client has a short request timeout. Only an explicit `answered` result contains a choice. These tools communicate decisions to the calling integration. They cannot execute a shell command, trigger a saved key, or replace a client's native approval flow.

### Local webhook

Set the environment variable AKP_WEBHOOK_TOKEN to the webhook token. Run this Python example from a local service or terminal.

```python
import json, os, time
from urllib.request import Request, urlopen

def post(**data):
    req = Request("http://127.0.0.1:8765/api/live/webhook",
                  data=json.dumps(data).encode(),
                  headers={"Content-Type": "application/json",
                           "Authorization": "Bearer " + os.environ["AKP_WEBHOOK_TOKEN"]})
    with urlopen(req, timeout=5) as response:
        return json.load(response)

item = post(title="Build finished", choices=["Review", "Later"], priority=2, ttl=30)
while item["status"] == "pending":
    time.sleep(1)
    item = post(id=item["id"])
print(item["status"], item.get("answer"))
```

Omit choices for a simple alert. Send title and progress to display a percentage. Include the same id, title and updated progress to refresh it.

### Studio Python action

```python
uid = notify_deck("Start recording?", ["Start", "Cancel"], ttl=30)
print(uid)
# Use notification_result(uid) to check the answer later.
```

## Delivery and limits

Up to 20 items share the deck, including Canvas. Priority ranges from 0 to 2 and defaults to 1. At equal priority questions come first, then other messages, in arrival order. Canvas sits below notifications. A display expires after 60 seconds by default. Set ttl from 1 to 3600 seconds, including queue time. Updating a display resets its lifetime. Keep titles within 80 characters and use up to four distinct choices of 10 characters each.

Temporary displays intercept normal key actions. Dismiss on the fifth bottom key. Studio restores the current profile when the queue empties. The last 50 completed items are available until cleared or Studio exits. Clearing history also removes those results from polling.
