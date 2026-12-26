import type { SVGProps } from 'react';

interface BuiltinVectorIconProps extends SVGProps<SVGSVGElement> {
  name: string;
  size?: number;
}

/**
 * Crisp 24×24 SVG renderings matching every built-in Pillow vector icon in backend/renderer.py.
 */
export function BuiltinVectorIcon({
  name,
  size = 20,
  ...rest
}: BuiltinVectorIconProps) {
  const key = (name || 'none').toLowerCase();
  const baseProps: SVGProps<SVGSVGElement> = {
    viewBox: '0 0 24 24',
    width: size,
    height: size,
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 2,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
    ...rest,
  };

  switch (key) {
    case 'none':
      return (
        <svg {...baseProps}>
          <circle cx="12" cy="12" r="8" strokeDasharray="3 3" opacity="0.55" />
          <path d="M8.5 15.5l7-7" opacity="0.65" />
        </svg>
      );

    case 'python':
      return (
        <svg {...baseProps} stroke="none">
          <rect x="4.5" y="3.5" width="11" height="9" rx="3.5" fill="#3776AB" />
          <rect x="8.5" y="11.5" width="11" height="9" rx="3.5" fill="#FFD43B" />
          <circle cx="8" cy="7" r="1.2" fill="#FFFFFF" />
          <circle cx="16" cy="17" r="1.2" fill="#1E232D" />
        </svg>
      );

    case 'terminal':
      return (
        <svg {...baseProps}>
          <rect x="3" y="5" width="18" height="14" rx="3" />
          <path d="M7.2 9.5l3 2.5-3 2.5" />
          <path d="M12.2 14.5h4.6" />
        </svg>
      );

    case 'play':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M7 5.2l12 6.8-12 6.8V5.2z" />
        </svg>
      );

    case 'pause':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <rect x="6" y="5" width="4.2" height="14" rx="1.4" />
          <rect x="13.8" y="5" width="4.2" height="14" rx="1.4" />
        </svg>
      );

    case 'next':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M5 5.5l10.2 6.5L5 18.5V5.5z" />
          <rect x="16.4" y="5.5" width="2.8" height="13" rx="1" />
        </svg>
      );

    case 'prev':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M19 5.5L8.8 12 19 18.5V5.5z" />
          <rect x="4.8" y="5.5" width="2.8" height="13" rx="1" />
        </svg>
      );

    case 'volume':
      return (
        <svg {...baseProps}>
          <path
            d="M4 9.5h3.5L12.5 5v14l-5-4.5H4z"
            fill="currentColor"
            stroke="none"
          />
          <path d="M15.4 8.6a4.8 4.8 0 0 1 0 6.8" />
          <path d="M18.1 6a8.2 8.2 0 0 1 0 12" />
        </svg>
      );

    case 'mute':
      return (
        <svg {...baseProps}>
          <path
            d="M4 9.5h3.5L12.5 5v14l-5-4.5H4z"
            fill="currentColor"
            stroke="none"
          />
          <path d="M15.6 8.8l5 6.4" stroke="#ef4444" strokeWidth="2.3" />
          <path d="M20.6 8.8l-5 6.4" stroke="#ef4444" strokeWidth="2.3" />
        </svg>
      );

    case 'music':
      return (
        <svg {...baseProps}>
          <circle cx="7.5" cy="17" r="2.5" fill="currentColor" stroke="none" />
          <circle cx="16.5" cy="15.2" r="2.5" fill="currentColor" stroke="none" />
          <path d="M9.5 16.5V6.5l9-1.8v10" strokeWidth="2.2" />
        </svg>
      );

    case 'globe':
      return (
        <svg {...baseProps}>
          <circle cx="12" cy="12" r="8" />
          <ellipse cx="12" cy="12" rx="3.8" ry="8" />
          <path d="M4 12h16" />
        </svg>
      );

    case 'folder':
      return (
        <svg {...baseProps}>
          <path d="M3.5 8.5h17v9.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V8.5z" />
          <path d="M3.5 8.5V6a1.5 1.5 0 0 1 1.5-1.5h4.8l1.7 2.2h-8z" fill="currentColor" stroke="none" />
        </svg>
      );

    case 'back':
    case 'arrow-left':
      return (
        <svg {...baseProps} strokeWidth="2.2">
          <path d="M19 12H6" />
          <path d="M11.5 6.5L6 12l5.5 5.5" />
        </svg>
      );

    case 'arrow-right':
      return (
        <svg {...baseProps} strokeWidth="2.2">
          <path d="M5 12h13" />
          <path d="M12.5 6.5L18 12l-5.5 5.5" />
        </svg>
      );

    case 'bolt':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M13.2 3.2L6.4 12.6h5.2L10 20.8l7.6-9.8h-5.2l.8-7.8z" />
        </svg>
      );

    case 'keyboard':
      return (
        <svg {...baseProps}>
          <rect x="3" y="6.5" width="18" height="11" rx="2.5" />
          <rect x="6" y="9.5" width="2" height="2" rx="0.4" fill="currentColor" stroke="none" />
          <rect x="9.5" y="9.5" width="2" height="2" rx="0.4" fill="currentColor" stroke="none" />
          <rect x="13" y="9.5" width="2" height="2" rx="0.4" fill="currentColor" stroke="none" />
          <rect x="16.5" y="9.5" width="2" height="2" rx="0.4" fill="currentColor" stroke="none" />
          <rect x="7.5" y="13.5" width="9" height="1.8" rx="0.6" fill="currentColor" stroke="none" />
        </svg>
      );

    case 'app':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <rect x="4.5" y="4.5" width="6.5" height="6.5" rx="1.8" />
          <rect x="13" y="4.5" width="6.5" height="6.5" rx="1.8" />
          <rect x="4.5" y="13" width="6.5" height="6.5" rx="1.8" />
          <rect x="13" y="13" width="6.5" height="6.5" rx="1.8" />
        </svg>
      );

    case 'webhook':
      return (
        <svg {...baseProps}>
          <circle cx="12" cy="6.5" r="2.4" />
          <circle cx="6.5" cy="17" r="2.4" />
          <circle cx="17.5" cy="17" r="2.4" />
          <path d="M10.8 8.7l-3.1 6" />
          <path d="M13.2 8.7l3.1 6" />
        </svg>
      );

    case 'sun':
      return (
        <svg {...baseProps}>
          <circle cx="12" cy="12" r="4" fill="currentColor" stroke="none" />
          <path d="M12 3.2v2.4M12 18.4v2.4M3.2 12h2.4M18.4 12h2.4M5.8 5.8l1.7 1.7M16.5 16.5l1.7 1.7M18.2 5.8l-1.7 1.7M7.5 16.5l-1.7 1.7" />
        </svg>
      );

    case 'moon':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M18.8 14.5A7.2 7.2 0 0 1 9.5 5.2a7.5 7.5 0 1 0 9.3 9.3z" />
        </svg>
      );

    case 'power':
      return (
        <svg {...baseProps} strokeWidth="2.2">
          <path d="M12 3.5v7.5" />
          <path d="M6.8 6.8a7.4 7.4 0 1 0 10.4 0" />
        </svg>
      );

    case 'clock':
      return (
        <svg {...baseProps}>
          <circle cx="12" cy="12" r="8" />
          <path d="M12 7.5V12l3.4 1.8" />
        </svg>
      );

    case 'cpu':
      return (
        <svg {...baseProps}>
          <rect x="6.5" y="6.5" width="11" height="11" rx="2" />
          <rect x="9.6" y="9.6" width="4.8" height="4.8" rx="0.9" fill="currentColor" stroke="none" />
          <path d="M9 3.5v3M12 3.5v3M15 3.5v3M9 17.5v3M12 17.5v3M15 17.5v3M3.5 9h3M3.5 12h3M3.5 15h3M17.5 9h3M17.5 12h3M17.5 15h3" />
        </svg>
      );

    case 'ram':
      return (
        <svg {...baseProps}>
          <rect x="3.5" y="7.5" width="17" height="8" rx="1.8" />
          <rect x="6.2" y="10" width="2.5" height="3" rx="0.5" fill="currentColor" stroke="none" />
          <rect x="10.75" y="10" width="2.5" height="3" rx="0.5" fill="currentColor" stroke="none" />
          <rect x="15.3" y="10" width="2.5" height="3" rx="0.5" fill="currentColor" stroke="none" />
          <path d="M7.5 15.5v3.2M12 15.5v3.2M16.5 15.5v3.2" />
        </svg>
      );

    case 'network':
      return (
        <svg {...baseProps} strokeWidth="2.1">
          <path d="M8.5 18.5v-13" />
          <path d="M5.2 9l3.3-3.5L11.8 9" />
          <path d="M15.5 5.5v13" />
          <path d="M12.2 15l3.3 3.5 3.3-3.5" />
        </svg>
      );

    case 'disk':
      return (
        <svg {...baseProps}>
          <rect x="4.5" y="4.5" width="15" height="15" rx="2.6" />
          <circle cx="12" cy="11" r="3.6" />
          <circle cx="12" cy="11" r="1" fill="currentColor" stroke="none" />
        </svg>
      );

    case 'calc':
      return (
        <svg {...baseProps}>
          <rect x="5.5" y="3.5" width="13" height="17" rx="2.2" />
          <rect x="8.2" y="6.2" width="7.6" height="3" rx="0.6" fill="currentColor" stroke="none" />
          <circle cx="9.5" cy="12.8" r="1.2" fill="currentColor" stroke="none" />
          <circle cx="14.5" cy="12.8" r="1.2" fill="currentColor" stroke="none" />
          <circle cx="9.5" cy="16.8" r="1.2" fill="currentColor" stroke="none" />
          <circle cx="14.5" cy="16.8" r="1.2" fill="currentColor" stroke="none" />
        </svg>
      );

    case 'layers':
      return (
        <svg {...baseProps}>
          <path d="M12 4.2l7.8 3.9L12 12 4.2 8.1 12 4.2z" />
          <path d="M4.2 12l7.8 3.9 7.8-3.9" />
          <path d="M4.2 15.9L12 19.8l7.8-3.9" />
        </svg>
      );

    case 'star':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M12 3.4l2.5 5.3 5.8.7-4.3 4 1.1 5.7L12 16.3 6.9 19.1 8 13.4l-4.3-4 5.8-.7L12 3.4z" />
        </svg>
      );

    case 'check':
      return (
        <svg {...baseProps} strokeWidth="2.5">
          <path d="M5 12.4l4.8 4.8L19.2 6.8" />
        </svg>
      );

    case 'bell':
      return (
        <svg {...baseProps}>
          <path d="M18 16H6l1.3-5.2a4.8 4.8 0 0 1 9.4 0L18 16z" />
          <circle cx="12" cy="18.6" r="1.5" fill="currentColor" stroke="none" />
        </svg>
      );

    case 'bookmark':
      return (
        <svg {...baseProps} stroke="none" fill="currentColor">
          <path d="M6.5 4.2h11a1.5 1.5 0 0 1 1.5 1.5v14.8l-7-4.6-7 4.6V5.7a1.5 1.5 0 0 1 1.5-1.5z" />
        </svg>
      );

    default:
      return (
        <svg {...baseProps}>
          <circle cx="12" cy="12" r="6" />
        </svg>
      );
  }
}
