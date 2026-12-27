# Community profile gallery

Open **Profiles > Community**. Search by author, control or task and inspect the six-column preview. The last column contains the side displays. Choose **Add to My Profiles**, then **My Profiles > Use** when you want to switch. Importing the same layout twice creates a separate copy.

| Studio layout | What to try |
| --- | --- |
| Recording desk | Set up OBS WebSocket. Use Record and Chapter with a recording format that supports chapters. |
| Focus intervals | Tap a timer for a 25-minute session or a 5- or 15-minute break. |
| Slide operator | Focus your presentation app. Use F5, Escape and the arrow keys from the deck. |
| Code review | Focus VS Code on Windows or Linux to use its default file search and navigation shortcuts. |

The four starter layouts ship with Studio. **Refresh from GitHub** reads the latest gallery from the project's main branch for this session. If the request fails, Studio keeps the current list. It sends no profile data. The gallery accepts named controls defined in Studio and does not load arbitrary commands, scripts, plugins or external icons.

## Contribute a layout

1. Add an object to [gallery.json](../frontend/src/gallery.json) using an existing entry as a starting point. Use a unique name, a public author credit, a brief description with prerequisites and a six-digit hex accent color.
2. Set `keys` to 18 entries in row order, six per row. Use a label defined in [gallery.ts](../frontend/src/gallery.ts) or `null` for a blank position. Reserve positions 6, 12 and 18 for displays. Keep personal information and credentials out of the file.
3. Run `npm test` from `frontend`, preview the layout in Studio and test the controls you use.
4. Submit a pull request describing the workflow, operating system and apps you tested. New control definitions require a Studio release before older clients can read them.

For layouts with custom icons, scripts, or plugin settings, use [single-profile sharing](workspace-and-deck.md#sharing-one-profile).
