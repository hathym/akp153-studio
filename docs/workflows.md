# Variables, conditions and schedules

## Try a counter

1. Open the Action Library and add **Score counter** to a key.
2. Tap to add one. Hold for 700 ms to reset the value to zero.
3. Set another key's subtitle to `{{score}}`. Both keys now reflect the same counter.
4. To type the result into a focused app, add a **Type Text** key containing `Final score is {{score}}`.

**Profiles > Automation** lists local variables. Use **Set value** to create or change one, **Edit** to load it into the form or **Delete** to remove it. A missing variable displays as blank. On protocol v1 hardware, use **Set value** to reset a counter because the deck does not report key releases.

## Change Variable

Choose **Change Variable** on a key or inside a multi-action. Names are case-sensitive. Use up to 48 ASCII letters, digits or underscores and start with a letter or underscore.

| Operation | Behavior |
| --- | --- |
| Set text | Save the supplied text. Tokens such as `{{score}}` expand once at execution time. |
| Add or subtract | Add a signed whole number such as `1` or `-1`. A missing counter starts at zero. Inputs and results must fit in 18 digits. |
| Toggle true / false | Change `true` to `false`. Other values, including missing ones, become `true`. |
| Delete | Remove the variable. |

Studio stores up to 256 variables with up to 1,024 characters each in `variables.json` beside `config.json`. Values persist across restarts and are shared across profiles. Titles and subtitles in either key state, Type Text and Set text support tokens. Shell commands and Python code receive their original text.

Keep credentials out of variables. Values can appear on the device, in companion previews or in typed text. The local value store is separate from configuration backups and shared profiles. **Literal values written in an action's settings travel with that action.**

## If / Else

**Session status** in the Action Library shows a complete example. If `session` equals `Focus`, the key sets it to `Break`. Otherwise it sets it to `Focus`. Its subtitle is `{{session}}`.

Choose a variable or an OBS condition, then configure the **Then** and **Else** actions. Either branch can do nothing. Text comparisons are case-sensitive. Numeric comparisons use whole numbers. Missing values match only **Is missing**. A variable set to empty text still counts as set. If OBS tally is disconnected, Studio skips both OBS branches.

In a multi-action, **Run when** checks a condition immediately before the step. A skipped step has no delay. An earlier step can update the value used by a later one. To run one of two actions based on a single check, add **If / Else** as a step.

## Visual workflow builder and preview

On any **Multi-Action** key, click **Visual builder** in the Action inspector to edit multi-step workflows in a side-by-side flow map:

- **Build & reorder:** Use **Add Step**, **Add If / Else**, and **Add Wait** (in Sequence mode), drag step cards to reorder them, or click **Duplicate step** to clone the selected step. Changes save automatically as you edit.
- **Inspect branches at a glance:** Each **If / Else** node displays its **Then** and **Else** branch targets directly on the flow map, along with any conditional guard (`Only if ...`) and configured wait time.
- **Dry-run preview:** Click **Preview sequence** (or **Preview selected step** in Cycle/Random modes) to simulate variable updates, OBS recording/streaming checks, branch choices, and cumulative wait timing (`ms`) without running any real actions or advancing cycles.

## Weekly profile switches

Under **Profiles > Automation**, choose a profile, time and weekdays, then select **Add switch**. For example, switch to Work at 09:00 on weekdays and to Stream at 18:30 on Friday. Each switch is a single event. To switch back, add another event. Disable a rule to pause it or remove it to change the time.

- Studio checks the host computer's local clock while running. Missed minutes are skipped. A repeated local minute runs once per day during the same session.
- A profile can have 32 rules. Two enabled switches cannot share a weekday and time.
- Schedules work independently of foreground application switching. After a scheduled event, foreground switching pauses for one minute. You can still select another profile manually.
- Full configuration backups include schedules. Single-profile packages omit them, so adding a shared layout cannot schedule a switch.
