import type { SlotTarget } from '../api/studioApi';
import type { SlotConfig } from '../types/studio';

type Edit = { key: number; slot: SlotConfig; target: SlotTarget };
export type Failure = { edit: Edit; message: string };

function id(edit: Edit) {
  return JSON.stringify([edit.target, edit.key]);
}

export class SlotSaves {
  private publishDraft?: () => void;
  private pending = new Map<string, Edit>();
  private failed = new Map<string, Failure>();
  private tail = Promise.resolve();
  private writing = 0;
  private timer?: ReturnType<typeof setTimeout>;
  private write: (edit: Edit) => Promise<unknown>;
  private report: (failure?: Failure) => void;

  constructor(write: (edit: Edit) => Promise<unknown>, report: (failure?: Failure) => void) {
    this.write = write;
    this.report = report;
  }

  get dirty() {
    return Boolean(this.publishDraft || this.pending.size || this.writing || this.failed.size);
  }

  // Only the focused code editor buffers changes. Its callback schedules the
  // final slot snapshot synchronously before navigation or Test Run can proceed.
  bufferCode(publish: () => void) {
    this.publishDraft = publish;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => { void this.flush().catch(() => {}); }, 350);
  }

  schedule(edit: Edit, immediate = false) {
    this.pending.set(id(edit), edit);
    clearTimeout(this.timer);
    if (immediate) return this.flush();
    this.timer = setTimeout(() => { void this.flush().catch(() => {}); }, 180);
    return Promise.resolve();
  }

  flush() {
    const publish = this.publishDraft;
    this.publishDraft = undefined;
    publish?.();
    if (!this.pending.size) return this.tail;
    clearTimeout(this.timer);
    const batch = [...this.pending.values()];
    this.pending.clear();
    this.writing++;
    const task = this.tail.catch(() => {}).then(async () => {
      let error: Error | undefined;
      for (const edit of batch) {
        try {
          await this.write(edit);
          this.failed.delete(id(edit));
        } catch (reason) {
          error = reason instanceof Error ? reason : new Error('Save failed');
          this.failed.set(id(edit), { edit, message: error.message });
        }
      }
      this.writing--;
      this.report(this.failed.values().next().value);
      if (error) throw error;
    });
    this.tail = task;
    // Allow navigation back to the original page after reporting a failed save.
    void task.catch(() => { if (this.tail === task) this.tail = Promise.resolve(); });
    return task;
  }

  retry(edit: Edit) {
    if (this.pending.has(id(edit)) || this.writing) return;
    void this.schedule(edit, true).catch(() => {});
  }

  discard(edit: Edit) {
    this.failed.delete(id(edit));
    this.report(this.failed.values().next().value);
  }
}
