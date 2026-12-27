import {
  Activity,
  AppWindow,
  AudioLines,
  Code2,
  CornerUpLeft,
  Eye,
  FolderOpen,
  Globe,
  Headphones,
  Keyboard,
  Layers,
  MonitorCog,
  Moon,
  MousePointerClick,
  Music2,
  PanelTop,
  Puzzle,
  Radio,
  Send,
  SlidersHorizontal,
  SlidersVertical,
  Sparkles,
  Sun,
  Terminal,
  Type,
  Webhook,
  Workflow,
  Variable,
  GitBranch,
} from 'lucide-react';

interface ActionTypeIconProps {
  type: string;
  size?: number;
}

export function ActionTypeIcon({ type, size = 15 }: ActionTypeIconProps) {
  switch (type) {
    case 'python':
      return <Code2 size={size} />;
    case 'shell':
      return <Terminal size={size} />;
    case 'hotkey':
      return <Keyboard size={size} />;
    case 'text':
      return <Type size={size} />;
    case 'mouse':
      return <MousePointerClick size={size} />;
    case 'open_app':
      return <AppWindow size={size} />;
    case 'open_url':
      return <Globe size={size} />;
    case 'system':
      return <MonitorCog size={size} />;
    case 'window':
      return <PanelTop size={size} />;
    case 'media':
      return <Music2 size={size} />;
    case 'app_volume':
      return <SlidersVertical size={size} />;
    case 'audio_device':
      return <Headphones size={size} />;
    case 'sound':
      return <AudioLines size={size} />;
    case 'obs':
      return <Radio size={size} />;
    case 'ai_prompt':
      return <Sparkles size={size} />;
    case 'http':
      return <Webhook size={size} />;
    case 'udp':
      return <Send size={size} />;
    case 'variable':
      return <Variable size={size} />;
    case 'if_else':
      return <GitBranch size={size} />;
    case 'multi':
      return <Workflow size={size} />;
    case 'folder':
      return <FolderOpen size={size} />;
    case 'folder_back':
      return <CornerUpLeft size={size} />;
    case 'page':
      return <Layers size={size} />;
    case 'profile':
      return <SlidersHorizontal size={size} />;
    case 'brightness':
      return <Sun size={size} />;
    case 'sleep':
      return <Moon size={size} />;
    case 'widget':
      return <Activity size={size} />;
    case 'elgato_plugin':
      return <Puzzle size={size} />;
    default:
      return <Eye size={size} />;
  }
}
