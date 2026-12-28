import type { SlotTarget } from '../api/studioApi';
import type { SlotConfig } from '../types/studio';

type Edit = { key: number; slot: SlotConfig; target: SlotTarget };
export type Failure = { edit: Edit; message: string };

function id(edit: Edit) {
  return JSON.stringify([edit.target, edit.key]);
}

export class SlotSaves {
  private draftPublishers = new Map<string, () => void>();
  private pending = new Map<string, Edit>();
  private inflight = new Map<string, Edit>();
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
    return Boolean(this.draftPublishers.size || this.pending.size || this.writing || this.failed.size);
  }

  // Track buffered code editors by unique editor id so multiple editors
  // mounted on the same slot never clobber one another's pending drafts.
  bufferCode(publish: () => void, editorId = 'default') {
    this.draftPublishers.set(editorId, publish);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => { void this.flush().catch(() => {}); }, 350);
  }

  clearCode(editorId = 'default') {
    this.draftPublishers.delete(editorId);
  }

  hasPendingFor(target: SlotTarget, key: number): boolean {
    const editId = JSON.stringify([target, key]);
    return this.pending.has(editId) || this.inflight.has(editId);
  }

  schedule(edit: Edit, immediate = false) {
    this.pending.set(id(edit), edit);
    clearTimeout(this.timer);
    if (immediate) return this.flush();
    this.timer = setTimeout(() => { void this.flush().catch(() => {}); }, 180);
    return Promise.resolve();
  }

  flush() {
    const publishers = [...this.draftPublishers.values()];
    this.draftPublishers.clear();
    for (const publish of publishers) {
      publish();
    }
    if (!this.pending.size) return this.tail;
    clearTimeout(this.timer);
    const batch = [...this.pending.values()];
    this.pending.clear();
    for (const edit of batch) {
      this.inflight.set(id(edit), edit);
    }
    this.writing++;
    const task = this.tail.catch(() => {}).then(async () => {
      let error: Error | undefined;
      for (const edit of batch) {
        const editId = id(edit);
        try {
          await this.write(edit);
          this.failed.delete(editId);
        } catch (reason) {
          error = reason instanceof Error ? reason : new Error('Save failed');
          this.failed.set(editId, { edit, message: error.message });
        } finally {
          if (this.inflight.get(editId) === edit) {
            this.inflight.delete(editId);
          }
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
