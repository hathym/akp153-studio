import { useState } from 'react';
import { Button, Input, Switch, Text } from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import type { DeckProfile, ProfileSchedule } from '../types/studio';

const week = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function AutomationPanel({ profiles, activeProfileId, variables }: {
  profiles: DeckProfile[];
  activeProfileId: string;
  variables: Record<string, string>;
}) {
  const [pid, setPid] = useState(activeProfileId);
  const [time, setTime] = useState('09:00');
  const [days, setDays] = useState([0, 1, 2, 3, 4]);
  const [name, setName] = useState('');
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const selected = profiles.find(p => p.id === pid) || profiles[0];
  const rows = profiles.flatMap(profile => (profile.schedules || []).map((rule, index) =>
    ({ profile, rule, index }))).sort((a, b) => a.rule.time.localeCompare(b.rule.time));

  const save = async (task: () => Promise<unknown>, success: string) => {
    setBusy(true);
    setMessage('');
    try {
      await task();
      setMessage(success);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Save failed');
    } finally { setBusy(false); }
  };

  const schedule = (profile: DeckProfile, rules: ProfileSchedule[]) =>
    save(() => studioApi.setSchedules(profile.id, rules, profile.schedules || []), 'Schedule saved.');

  return <>
    {message && <div role="status" className="studio-automation-status">{message}</div>}
    <div className="params-stack studio-automation">
      <strong>Weekly profile switches</strong>
      <Text size="xs" tone="muted">Uses local time on the computer running Studio. Missed switches are skipped.</Text>
      <div className="studio-automation-row">
        <select className="studio-step-condition" aria-label="Scheduled profile" value={selected.id}
          onChange={e => setPid(e.target.value)}>
          {profiles.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <input type="time" aria-label="Switch time" className="studio-step-condition" value={time}
          onChange={e => setTime(e.target.value)} />
        <Button size="sm" variant="accent" disabled={busy || !days.length || !time}
          onClick={() => void schedule(selected, [...(selected.schedules || []), { time, days, enabled: true }])}>
          Add switch
        </Button>
      </div>
      <div className="studio-weekdays" role="group" aria-label="Days to switch">
        {week.map((label, day) => <button key={label} type="button" aria-pressed={days.includes(day)}
          onClick={() => setDays(prev => prev.includes(day) ? prev.filter(d => d !== day) : [...prev, day].sort())}>
          {label}
        </button>)}
      </div>
      {rows.map(({ profile, rule, index }) => (
        <div className="studio-automation-row" key={profile.id + '-' + index}>
          <div><strong>{rule.time} / {profile.name}</strong>
            <div className="studio-template-desc">{rule.days.map(d => week[d]).join(', ')}</div>
          </div>
          <Switch aria-label={`Enable ${profile.name} at ${rule.time}`} checked={rule.enabled !== false} disabled={busy}
            onCheckedChange={enabled => void schedule(profile, (profile.schedules || []).map((item, i) =>
              index === i ? { ...item, enabled } : item))} />
          <Button size="sm" variant="ghost" disabled={busy}
            onClick={() => void schedule(profile, (profile.schedules || []).filter((_, i) => i !== index))}>Remove</Button>
        </div>
      ))}
      <strong>Local variables</strong>
      <Text size="xs" tone="muted">Shared across profiles and saved on this computer. Use {'{{score}}'} in tile labels or Type Text. Keep secrets out of variables.</Text>
      <div className="studio-automation-row">
        <Input aria-label="Variable name" maxLength={48} placeholder="Name" value={name} onChange={e => setName(e.target.value)} />
        <Input aria-label="Variable value" maxLength={1024} placeholder="Value" value={value} onChange={e => setValue(e.target.value)} />
        <Button size="sm" variant="neutral" disabled={busy || !name}
          onClick={() => void save(() => studioApi.changeVariable(name, 'set', value), 'Variable saved.')}>Set value</Button>
      </div>
      {Object.entries(variables).map(([key, val]) => <div key={key} className="studio-automation-row">
        <div><code>{key}</code> = {val || '(empty)'}</div>
        <Button size="sm" variant="ghost" onClick={() => { setName(key); setValue(val); }}>Edit</Button>
        <Button size="sm" variant="ghost" disabled={busy}
          onClick={() => void save(() => studioApi.changeVariable(key, 'clear'), 'Variable removed.')}>Delete</Button>
      </div>)}
    </div>
  </>;
}
