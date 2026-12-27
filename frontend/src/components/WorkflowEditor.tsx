import { useState, type ReactNode } from 'react';
import { Button, Dialog } from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import { MULTI_STEP_TYPES } from '../constants/studio';
import type { MultiStep, SlotAction } from '../types/studio';

interface Props {
  steps: MultiStep[];
  mode: string;
  update: (next: MultiStep[]) => void;
  renderStep: (step: MultiStep, index: number) => ReactNode;
}

const label = (type?: string) => MULTI_STEP_TYPES.find(t => t.id === type)?.label || type || 'Do nothing';
type Preview = Awaited<ReturnType<typeof studioApi.previewSteps>>;

export function WorkflowEditor({ steps, mode, update, renderStep }: Props) {
  const [open, setOpen] = useState(false);
  const [selected, select] = useState(0);
  const index = Math.max(0, Math.min(steps.length - 1, selected));
  const [preview, setPreview] = useState<{ signature: string; data?: Preview; error?: string }>();
  const [busy, setBusy] = useState(false);
  const signature = open ? JSON.stringify([steps, mode, index]) : '';
  const shown = preview?.signature === signature ? preview : undefined;
  async function simulate() {
    setBusy(true);
    try {
      const data = await studioApi.previewSteps(mode, steps, index);
      setPreview({ signature, data });
    } catch (e) {
      setPreview({ signature, error: e instanceof Error ? e.message : 'Preview failed' });
    } finally { setBusy(false); }
  }
  function add(type: string) {
    select(steps.length);
    update([...steps, { type, params: type === 'hotkey' ? { keys: '' } : type === 'if_else'
      ? { condition: 'variable', operator: 'exists', variable: '' } : {}, delay_ms: type === 'delay' ? 1000 : type === 'hotkey' ? 200 : 0 }]);
  }
  function duplicate(i: number) {
    const next = [...steps];
    next.splice(i + 1, 0, structuredClone(steps[i]));
    update(next);
    select(i + 1);
  }
  const controls = <div className="workflow-controls">
    <Button size="sm" onClick={() => add('hotkey')}>Add Step</Button>
    <Button size="sm" onClick={() => add('if_else')}>Add If / Else</Button>
    {mode === 'sequence' && <Button size="sm" onClick={() => add('delay')}>Add Wait</Button>}
  </div>;

  return <>
    <Button variant="accent" onClick={() => setOpen(true)}>Visual builder</Button>
    {!open && <>{steps.map(renderStep)}{controls}</>}
    <Dialog.Root open={open} onOpenChange={v => { setOpen(v); setPreview(undefined); }}>
      <Dialog.Portal>
        <Dialog.Backdrop />
        <Dialog.Popup className="studio-dialog-popup workflow-editor">
          <Dialog.Title>Visual builder</Dialog.Title>
          <Dialog.Description>{mode === 'sequence' ? 'Steps run from top to bottom.' :
            mode === 'cycle' ? 'Each press advances one step.' : 'Each press chooses one step at random.'} Changes save as you edit.</Dialog.Description>
          {controls}
          <div className="workflow-columns">
            <div className="workflow-map" aria-label="Workflow steps">
              {!steps.length && <p>Add a step or a branch to start.</p>}
              {steps.map((step, i) => <div key={i}>
                {i > 0 && <div className="workflow-edge">{mode === 'sequence' ? '↓' : mode === 'cycle' ? 'Next press' : 'or'}</div>}
                <button type="button" aria-pressed={i === index} onClick={() => select(i)}
                  draggable onDragStart={e => e.dataTransfer.setData('application/x-studio-node', String(i))}
                  onDragOver={e => { if (e.dataTransfer.types.includes('application/x-studio-node')) e.preventDefault(); }}
                  onDrop={e => {
                    e.preventDefault();
                    const from = e.dataTransfer.getData('application/x-studio-node');
                    if (!from || !steps[Number(from)]) return;
                    const next = [...steps];
                    next.splice(i, 0, ...next.splice(Number(from), 1));
                    select(i);
                    update(next);
                  }}>
                  <strong>{i + 1}. {label(step.type)}</strong>
                  {step.condition && step.condition !== 'always' && <small>Only if {step.variable || step.condition}</small>}
                  {step.type === 'if_else' && <span className="workflow-branches">
                    {['then','else'].map(b => <span key={b}>{b === 'then' ? 'Then' : 'Else'}
                      <strong>{label((step.params?.[b] as SlotAction)?.type)}</strong></span>)}
                  </span>}
                  {!!step.delay_ms && (mode === 'sequence' || step.type === 'delay') && <small>{step.delay_ms} ms wait</small>}
                </button>
              </div>)}
            </div>
            <div className="params-stack">
              {steps[index] && <>
                <Button size="sm" onClick={() => duplicate(index)}>Duplicate step {index + 1}</Button>
                {renderStep(steps[index], index)}
              </>}
            </div>
          </div>
          <div className="workflow-preview">
            <Button disabled={busy || !steps.length} size="sm" onClick={() => void simulate()}>
              {mode === 'sequence' ? 'Preview sequence' : 'Preview selected step'}
            </Button>
            <small>Simulates variables and checks current OBS status. No actions run. Times include configured waits only.</small>
            {shown?.error && <div role="alert">{shown.error}</div>}
            {shown?.data && <div role="status">
              {shown.data.timeline.map(row => <div key={row.step}>
                {row.at} ms · {row.step}. {label(row.action)} · {row.status}
              </div>)}
              <strong>Total wait {shown.data.wait} ms</strong>
            </div>}
          </div>
          <Dialog.Actions><Dialog.Close render={<Button variant="accent">Done</Button>} /></Dialog.Actions>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  </>;
}
