import { useEffect, useRef, useState, type PointerEvent } from 'react';
import { Check, Crop } from 'lucide-react';
import { Button, Dialog, Slider, Text } from '@mercuryui/ui';

interface ImageCropDialogProps {
  file: File | null;
  onCancel: () => void;
  onConfirm: (croppedFile: File) => void;
}

const PREVIEW_SIZE = 220;
const EXPORT_SIZE = 256;

export function ImageCropDialog({ file, onCancel, onConfirm }: ImageCropDialogProps) {
  const [imgEl, setImgEl] = useState<HTMLImageElement | null>(null);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!file) {
      setImgEl(null);
      return;
    }
    let cancelled = false;
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      if (cancelled) return;
      setImgEl(img);
      setZoom(1);
      setOffset({ x: 0, y: 0 });
    };
    img.src = url;
    return () => {
      cancelled = true;
      URL.revokeObjectURL(url);
    };
  }, [file]);

  const drawToCanvas = (canvas: HTMLCanvasElement, size: number) => {
    if (!imgEl) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, size, size);
    ctx.fillStyle = '#0d0d10';
    ctx.fillRect(0, 0, size, size);

    const baseScale = Math.max(size / Math.max(1, imgEl.width), size / Math.max(1, imgEl.height));
    const scale = baseScale * zoom;
    const dw = imgEl.width * scale;
    const dh = imgEl.height * scale;
    const ratio = size / PREVIEW_SIZE;
    const dx = (size - dw) / 2 + offset.x * ratio;
    const dy = (size - dh) / 2 + offset.y * ratio;
    ctx.drawImage(imgEl, dx, dy, dw, dh);
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (canvas && imgEl) {
      drawToCanvas(canvas, PREVIEW_SIZE);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [imgEl, zoom, offset]);

  const handlePointerDown = (e: PointerEvent<HTMLCanvasElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = { sx: e.clientX, sy: e.clientY, ox: offset.x, oy: offset.y };
  };

  const handlePointerMove = (e: PointerEvent<HTMLCanvasElement>) => {
    if (!dragRef.current) return;
    setOffset({
      x: dragRef.current.ox + (e.clientX - dragRef.current.sx),
      y: dragRef.current.oy + (e.clientY - dragRef.current.sy),
    });
  };

  const handlePointerUp = () => {
    dragRef.current = null;
  };

  const handleCropConfirm = () => {
    if (!file || !imgEl) return;
    const out = document.createElement('canvas');
    out.width = EXPORT_SIZE;
    out.height = EXPORT_SIZE;
    drawToCanvas(out, EXPORT_SIZE);
    out.toBlob((blob) => {
      if (!blob) {
        onConfirm(file);
        return;
      }
      const stem = file.name.replace(/\.[^.]+$/, '');
      onConfirm(new File([blob], `${stem}.png`, { type: 'image/png' }));
    }, 'image/png');
  };

  return (
    <Dialog.Root
      open={Boolean(file)}
      onOpenChange={(open) => {
        if (!open) onCancel();
      }}
    >
      <Dialog.Portal>
        <Dialog.Backdrop />
        <Dialog.Popup className="studio-crop-popup">
          <Dialog.Title>Crop Tile Image</Dialog.Title>
          <Dialog.Description>
            Drag to reposition and zoom to frame your 1:1 LCD key icon.
          </Dialog.Description>

          <div className="studio-crop-stage">
            <canvas
              ref={canvasRef}
              width={PREVIEW_SIZE}
              height={PREVIEW_SIZE}
              className="studio-crop-canvas"
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
            />
            <Text size="xs" tone="muted">
              Drag image to pan
            </Text>
          </div>

          <Slider
            label="Zoom"
            value={zoom}
            min={1}
            max={3}
            step={0.05}
            formatValue={(v) => `${v.toFixed(2)}×`}
            onValueChange={(v) => setZoom(Array.isArray(v) ? v[0] : v)}
          />

          <Dialog.Actions>
            <Button variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
            {file && (
              <Button variant="neutral" leftIcon={<Crop size={14} />} onClick={() => onConfirm(file)}>
                Use Original
              </Button>
            )}
            <Button variant="accent" leftIcon={<Check size={15} />} onClick={handleCropConfirm}>
              Crop &amp; Upload
            </Button>
          </Dialog.Actions>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
