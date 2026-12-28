import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';

const storageKey = 'akp153.inspectorWidth';
const defaultWidth = 416;
const minWidth = 360;
const maxWidth = () => Math.max(minWidth, window.innerWidth - 480);

function savedWidth() {
  try {
    const saved = Number(localStorage.getItem(storageKey));
    if (Number.isFinite(saved) && saved >= minWidth) return saved;
  } catch {
    // Storage can be disabled in embedded browsers.
  }
  return defaultWidth;
}

export function ResizableInspector({ children }: { children: ReactNode }) {
  const [preferred, setPreferred] = useState(savedWidth);
  const [maximum, setMaximum] = useState(maxWidth);
  const [dragging, setDragging] = useState(false);
  const start = useRef({ x: 0, width: 0 });
  const clamp = (n: number) => Math.round(Math.min(maximum, Math.max(minWidth, n)));
  const width = clamp(preferred);

  const selfResize = useRef(false);

  useLayoutEffect(() => {
    // Mercury's LiquidTabs measures its indicator only on window resize.
    selfResize.current = true;
    try {
      window.dispatchEvent(new Event('resize'));
    } finally {
      selfResize.current = false;
    }
  }, [width]);

  useEffect(() => {
    const resize = () => {
      if (selfResize.current) return;
      setMaximum(maxWidth());
    };
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, []);

  useEffect(() => {
    if (dragging) return;
    try {
      localStorage.setItem(storageKey, String(preferred));
    } catch {
      // Resizing still works for this session.
    }
  }, [dragging, preferred]);

  return (
    <div className="inspector-pane" style={{ width }}>
      <div
        className="inspector-divider"
        role="separator"
        tabIndex={0}
        aria-label="Resize slot inspector"
        aria-orientation="vertical"
        aria-valuemin={minWidth}
        aria-valuemax={maximum}
        aria-valuenow={width}
        aria-valuetext={width + ' pixels'}
        title="Drag to resize · Double-click to reset"
        onPointerDown={e => {
          if (!e.isPrimary || e.button !== 0) return;
          start.current = { x: e.clientX, width };
          e.currentTarget.setPointerCapture(e.pointerId);
          setDragging(true);
        }}
        onPointerMove={e => {
          if (e.currentTarget.hasPointerCapture(e.pointerId) && e.isPrimary) {
            setPreferred(clamp(start.current.width + start.current.x - e.clientX));
          }
        }}
        onLostPointerCapture={() => setDragging(false)}
        onDoubleClick={() => setPreferred(defaultWidth)}
        onKeyDown={e => {
          const step = e.shiftKey ? 64 : 16;
          switch (e.key) {
            case 'ArrowLeft': setPreferred(clamp(width + step)); break;
            case 'ArrowRight': setPreferred(clamp(width - step)); break;
            case 'Home': setPreferred(minWidth); break;
            case 'End': setPreferred(maximum); break;
            case 'Enter': setPreferred(defaultWidth); break;
            default: return;
          }
          e.preventDefault();
          e.stopPropagation();
        }}
      />
      {children}
    </div>
  );
}
