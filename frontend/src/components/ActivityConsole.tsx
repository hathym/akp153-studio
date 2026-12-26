import { useEffect, useRef } from 'react';
import { Terminal, Trash2 } from 'lucide-react';
import { Badge, Button, Surface, Text } from '@mercuryui/ui';
import type { LogEntry } from '../types/studio';

interface ActivityConsoleProps {
  logs: LogEntry[];
  onClear: () => void;
}

export function ActivityConsole({ logs, onClear }: ActivityConsoleProps) {
  const bodyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = bodyRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [logs]);

  return (
    <Surface as="section" tone="subtle" radius="lg" className="console-panel">
      <div className="console-header">
        <div className="console-title-row">
          <Terminal size={14} className="console-icon" />
          <span className="console-title">Live Activity &amp; Python Output</span>
          <Badge tone="neutral" size="sm">
            {logs.length}
          </Badge>
        </div>
        <Button
          variant="ghost"
          size="sm"
          leftIcon={<Trash2 size={13} />}
          onClick={onClear}
          disabled={logs.length === 0}
        >
          Clear
        </Button>
      </div>

      <div ref={bodyRef} className="console-body" aria-live="polite">
        {logs.length === 0 ? (
          <Text size="xs" tone="muted" className="console-empty">
            Press a key on your AKP153 or click Test Run to inspect live execution output.
          </Text>
        ) : (
          logs.map((entry, idx) => (
            <div key={`${entry.ts}-${idx}`} className="log-row">
              <span className={`log-pip log-pip-${entry.level}`} aria-hidden="true" />
              <span className="log-ts">{entry.ts}</span>
              <span className={`log-msg log-${entry.level}`}>{entry.message}</span>
            </div>
          ))
        )}
      </div>
    </Surface>
  );
}
