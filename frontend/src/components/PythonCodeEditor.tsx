import { createContext, memo, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import type { SlotSaves } from '../hooks/slotSaves';
import { Check, Copy, Maximize2, Minimize2, Sparkles } from 'lucide-react';
import { Button, Input } from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';

export const CodeEditContext = createContext<{ saves: SlotSaves; address: string } | null>(null);

interface PythonCodeEditorProps {
  value: string;
  placeholder?: string;
  mode?: 'action' | 'widget';
  editorKey?: string;
  onChange: (code: string) => void;
}

const PY_KEYWORDS = new Set([
  'False', 'None', 'True', 'and', 'as', 'assert', 'async', 'await', 'break',
  'case', 'class', 'continue', 'def', 'del', 'elif', 'else', 'except',
  'finally', 'for', 'from', 'global', 'if', 'import', 'in', 'is', 'lambda',
  'match', 'nonlocal', 'not', 'or', 'pass', 'raise', 'return', 'try',
  'while', 'with', 'yield',
]);

const PY_CONSTANTS = new Set(['True', 'False', 'None']);

const PY_BUILTINS = new Set([
  'abs', 'all', 'any', 'bool', 'bytes', 'callable', 'chr', 'dict', 'dir',
  'divmod', 'enumerate', 'eval', 'exec', 'filter', 'float', 'format',
  'getattr', 'hasattr', 'hash', 'hex', 'id', 'input', 'int', 'isinstance',
  'issubclass', 'iter', 'len', 'list', 'map', 'max', 'min', 'next', 'object',
  'open', 'ord', 'pow', 'print', 'property', 'range', 'repr', 'reversed',
  'round', 'set', 'setattr', 'slice', 'sorted', 'staticmethod', 'str', 'sum',
  'super', 'tuple', 'type', 'vars', 'zip',
  // AKP153 Studio built-in helpers
  'slot', 'toggled', 'set_tile_text', 'set_brightness', 'switch_profile',
  'goto_page', 'enter_folder', 'exit_folder',
]);

// Combined Python tokenizer (ordered by priority)
const PY_TOKEN_RE =
  /(#[^\n]*)|([furbFURB]{0,2}(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?))|(@[A-Za-z_]\w*)|(\b(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.[\d_]*)?(?:[eE][+-]?\d+)?)\b)|(\b[A-Za-z_]\w*\b)|([()[\]{},.:;+\-*/%=<>!&|^~]+)/g;

function highlightPython(code: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let prevKeyword = '';
  let key = 0;

  PY_TOKEN_RE.lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = PY_TOKEN_RE.exec(code)) !== null) {
    if (match.index > lastIndex) {
      const gap = code.slice(lastIndex, match.index);
      nodes.push(gap);
      if (gap.includes('\n')) prevKeyword = '';
    }

    const [full, comment, strLit, decorator, numLit, ident, punct] = match;
    if (comment) {
      nodes.push(<span key={key++} className="py-tok-comment">{comment}</span>);
    } else if (strLit) {
      nodes.push(<span key={key++} className="py-tok-string">{strLit}</span>);
      prevKeyword = '';
    } else if (decorator) {
      nodes.push(<span key={key++} className="py-tok-decorator">{decorator}</span>);
      prevKeyword = '';
    } else if (numLit) {
      nodes.push(<span key={key++} className="py-tok-number">{numLit}</span>);
      prevKeyword = '';
    } else if (ident) {
      if (PY_CONSTANTS.has(ident)) {
        nodes.push(<span key={key++} className="py-tok-number">{ident}</span>);
        prevKeyword = '';
      } else if (PY_KEYWORDS.has(ident)) {
        nodes.push(<span key={key++} className="py-tok-keyword">{ident}</span>);
        prevKeyword = ident === 'def' || ident === 'class' ? ident : '';
      } else if (prevKeyword === 'def' || prevKeyword === 'class') {
        nodes.push(<span key={key++} className="py-tok-defname">{ident}</span>);
        prevKeyword = '';
      } else if (PY_BUILTINS.has(ident)) {
        nodes.push(<span key={key++} className="py-tok-builtin">{ident}</span>);
        prevKeyword = '';
      } else {
        // Peek ahead for function call `foo(`
        const nextChar = code[match.index + full.length];
        if (nextChar === '(') {
          nodes.push(<span key={key++} className="py-tok-call">{ident}</span>);
        } else {
          nodes.push(ident);
        }
        prevKeyword = '';
      }
    } else if (punct) {
      nodes.push(<span key={key++} className="py-tok-punct">{punct}</span>);
      if (punct !== '.') prevKeyword = '';
    }

    lastIndex = match.index + full.length;
  }

  if (lastIndex < code.length) {
    nodes.push(code.slice(lastIndex));
  }

  return nodes;
}

// Chunk at complete lines so editing a token doesn't rebuild every span below it.
// A multi-line string must stay in the same chunk as its opening delimiter.
const HighlightChunk = memo(function HighlightChunk({ code }: { code: string }) {
  return <>{highlightPython(code)}</>;
});

function highlightChunks(value: string) {
  const chunks: ReactNode[] = [];
  let start = 0;
  let lines = 0;
  const multiline = value.includes('"""') || value.includes("'''");
  const boundaries = multiline ? new RegExp(PY_TOKEN_RE.source + '|\\n', 'g') : /\n/g;
  let match;
  while ((match = boundaries.exec(value))) {
    if (match[0] !== '\n' || ++lines < 24) continue;
    chunks.push(<HighlightChunk key={chunks.length} code={value.slice(start, boundaries.lastIndex)} />);
    start = boundaries.lastIndex;
    lines = 0;
  }
  const tail = value.slice(start) + (value.endsWith('\n') ? '\n' : '');
  chunks.push(<HighlightChunk key={chunks.length} code={tail} />);
  return chunks;
}

export function PythonCodeEditor(props: PythonCodeEditorProps) {
  const target = useContext(CodeEditContext);
  const remountKey = target?.address ? `${target.address}:${props.editorKey ?? ''}` : props.editorKey;
  return <CodeEditor key={remountKey} {...props} saves={target?.saves} />;
}

function CodeEditor({
  value: saved,
  placeholder,
  mode = 'action',
  onChange: publish,
  saves,
}: PythonCodeEditorProps & { saves?: SlotSaves }) {
  const editorId = useId();
  const [draft, setDraft] = useState<string>();
  const value = draft ?? saved;
  useEffect(() => () => { saves?.clearCode(editorId); }, [saves, editorId]);
  const onChange = (code: string) => {
    // AI Studio drafts must invalidate script approval immediately.
    if (!saves) return publish(code);
    setDraft(code);
    saves.bufferCode(() => {
      setDraft(undefined);
      publish(code);
    }, editorId);
  };
  const flushDraft = () => {
    if (draft !== undefined) void saves?.flush().catch(() => {});
  };
  const [expanded, setExpanded] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [copilotPrompt, setCopilotPrompt] = useState('');
  const [copilotBusy, setCopilotBusy] = useState(false);
  const [copilotErr, setCopilotErr] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const preRef = useRef<HTMLPreElement>(null);
  const gutterRef = useRef<HTMLDivElement>(null);
  const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'failed'>('idle');

  useEffect(() => {
    if (copyStatus === 'idle') return;
    const timer = window.setTimeout(() => setCopyStatus('idle'), copyStatus === 'failed' ? 5000 : 1800);
    return () => window.clearTimeout(timer);
  }, [copyStatus]);

  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopyStatus('copied');
    } catch {
      textareaRef.current?.focus();
      textareaRef.current?.select();
      setCopyStatus('failed');
    }
  };

  const runCopilot = async () => {
    if (!copilotPrompt.trim()) return;
    setCopilotBusy(true);
    setCopilotErr('');
    try {
      const res = await studioApi.generatePythonCode({
        instruction: copilotPrompt.trim(),
        existing_code: value,
        mode,
      });
      if (res.code) {
        setDraft(undefined);
        saves?.clearCode(editorId);
        publish(res.code);
        setCopilotPrompt('');
        setCopilotOpen(false);
      }
    } catch (err) {
      setCopilotErr(err instanceof Error ? err.message : 'AI generation failed');
    } finally {
      setCopilotBusy(false);
    }
  };

  const lineCount = useMemo(() => Math.max(1, value.split('\n').length), [value]);
  const highlighted = useMemo(() => highlightChunks(value), [value]);
  const numbers = useMemo(() => Array.from({ length: lineCount }, (_, i) => i + 1).join('\n'), [lineCount]);

  const syncScroll = () => {
    const ta = textareaRef.current;
    if (!ta) return;
    if (preRef.current) {
      preRef.current.scrollTop = ta.scrollTop;
      preRef.current.scrollLeft = ta.scrollLeft;
    }
    if (gutterRef.current) {
      gutterRef.current.scrollTop = ta.scrollTop;
    }
  };

  useLayoutEffect(() => {
    const ta = textareaRef.current;
    const pre = preRef.current;
    const gutter = gutterRef.current;
    if (!ta || !pre || !gutter) return;
    // The textarea's scrollbars reduce its viewport. Match the scroll limits
    // so the highlight layer and line numbers reach the same final row/column.
    const resize = () => {
      pre.style.width = ta.clientWidth + 'px';
      pre.style.height = gutter.style.height = ta.clientHeight + 'px';
      syncScroll();
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(ta);
    return () => observer.disconnect();
  }, []);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    const ta = e.currentTarget;
    const start = ta.selectionStart;
    const end = ta.selectionEnd;

    if (e.key === 'Tab') {
      e.preventDefault();
      if (e.shiftKey) {
        const lineStart = value.lastIndexOf('\n', start - 1) + 1;
        const linePrefix = value.slice(lineStart, start);
        const remove = linePrefix.startsWith('    ')
          ? 4
          : linePrefix.match(/^ +/)?.[0].length || 0;
        if (remove > 0) {
          const next = value.slice(0, lineStart) + value.slice(lineStart + remove);
          onChange(next);
          requestAnimationFrame(() => {
            ta.selectionStart = Math.max(lineStart, start - remove);
            ta.selectionEnd = Math.max(lineStart, end - remove);
          });
        }
      } else {
        const next = value.slice(0, start) + '    ' + value.slice(end);
        onChange(next);
        requestAnimationFrame(() => {
          ta.selectionStart = ta.selectionEnd = start + 4;
        });
      }
      return;
    }

    if (e.key === 'Enter') {
      const lineStart = value.lastIndexOf('\n', start - 1) + 1;
      const currentLine = value.slice(lineStart, start);
      const indent = currentLine.match(/^\s*/)?.[0] || '';
      const extra = currentLine.trimEnd().endsWith(':') ? '    ' : '';
      if (indent || extra) {
        e.preventDefault();
        const insert = '\n' + indent + extra;
        const next = value.slice(0, start) + insert + value.slice(end);
        onChange(next);
        requestAnimationFrame(() => {
          ta.selectionStart = ta.selectionEnd = start + insert.length;
        });
      }
    }
  };

  return (
    <div className={`py-editor-shell${expanded ? ' expanded' : ''}`}>
      <div className="py-editor-bar">
        <span className="py-editor-lang">
          <span className="py-editor-dot" aria-hidden="true" />
          Python 3
        </span>
        <div className="py-editor-bar-right">
          <button
            type="button"
            className="py-editor-ai-btn"
            title="Copy all Python code"
            disabled={!value}
            onClick={copyCode}
          >
            {copyStatus === 'copied' ? <Check size={12} /> : <Copy size={12} />}
            <span aria-live="polite">{copyStatus === 'copied' ? 'Copied' : 'Copy'}</span>
          </button>
          <button
            type="button"
            className={`py-editor-ai-btn${copilotOpen ? ' active' : ''}`}
            onClick={() => {
              setCopilotOpen((o) => !o);
              setCopilotErr('');
            }}
          >
            <Sparkles size={12} />
            <span>AI Copilot</span>
          </button>
          <span className="py-editor-lines">
            {lineCount} {lineCount === 1 ? 'line' : 'lines'}
          </span>
          <button
            type="button"
            className="py-editor-expand-btn"
            title={expanded ? 'Compact height' : 'Expand height'}
            aria-label={expanded ? 'Compact editor height' : 'Expand editor height'}
            onClick={() => setExpanded((x) => !x)}
          >
            {expanded ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
          </button>
        </div>
      </div>

      {copyStatus === 'failed' && (
        <div className="py-copilot-bar" role="status">
          Clipboard unavailable. Code selected. Press Ctrl+C or ⌘C to copy.
        </div>
      )}

      {copilotOpen && (
        <div className="py-copilot-bar">
          <div className="studio-hotkey-row">
            <Input
              value={copilotPrompt}
              placeholder={
                mode === 'widget'
                  ? 'e.g. Poll local Ollama or fetch ETH price…'
                  : 'e.g. Format clipboard JSON & toast result…'
              }
              onChange={(e) => setCopilotPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  void runCopilot();
                }
              }}
            />
            <Button
              type="button"
              size="sm"
              variant="accent"
              loading={copilotBusy}
              disabled={!copilotPrompt.trim()}
              onClick={() => void runCopilot()}
            >
              Write
            </Button>
          </div>
          {copilotErr && <div className="py-copilot-err">{copilotErr}</div>}
        </div>
      )}

      <div className="py-editor-body">
        <div ref={gutterRef} className="py-editor-gutter" aria-hidden="true">
          {numbers}
        </div>

        <div className="py-editor-stage">
          <pre ref={preRef} className="py-editor-pre" aria-hidden="true">
            {value ? highlighted : <span className="py-editor-placeholder">{placeholder}</span>}
          </pre>
          <textarea
            ref={textareaRef}
            className="py-editor-textarea"
            value={value}
            spellCheck={false}
            autoCapitalize="off"
            autoComplete="off"
            autoCorrect="off"
            wrap="off"
            aria-label="Python code editor"
            onChange={(e) => onChange(e.target.value)}
            onBlur={flushDraft}
            onScroll={syncScroll}
            onKeyDown={handleKeyDown}
          />
        </div>
      </div>
    </div>
  );
}
