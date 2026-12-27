import { AutomationPanel } from './AutomationPanel';
import { ProfileGallery } from './ProfileGallery';
import { studioApi } from '../api/studioApi';
import { useMemo, useRef, useState } from 'react';
import { Check, Layers, Plus, Sparkles, Trash2 } from 'lucide-react';
import {
  Badge,
  Button,
  DataTable,
  Dialog,
  Divider,
  ExpressionScope,
  FormField,
  Input,
  LiquidTabs,
  Popover,
  Text,
  type DataColumn,
} from '@mercuryui/ui';
import type { DeckProfile, ProfileTemplateMeta } from '../types/studio';

interface ProfileManagerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profiles: DeckProfile[];
  templates: ProfileTemplateMeta[];
  activeProfileId: string;
  variables: Record<string, string>;
  onCreateProfile: (name: string, appMatch: string) => Promise<void>;
  onCreateFromTemplate: (templateId: string) => Promise<void>;
  onUpdateProfile: (pid: string, patch: { name?: string; app_match?: string }) => Promise<void>;
  onDuplicateProfile: (pid: string) => Promise<void>;
  onDeleteProfile: (pid: string) => Promise<void>;
  onActivateProfile: (pid: string) => Promise<void>;
}

function InlineEditableCell({
  value,
  placeholder,
  mono = false,
  ariaLabel,
  onCommit,
}: {
  value: string;
  placeholder: string;
  mono?: boolean;
  ariaLabel: string;
  onCommit: (next: string) => void;
}) {
  const [draft, setDraft] = useState(value);

  return (
    <input
      type="text"
      className={`studio-table-inline-input${mono ? ' mono' : ''}`}
      value={draft}
      placeholder={placeholder}
      aria-label={ariaLabel}
      onClick={(e) => e.stopPropagation()}
      onChange={(e) => setDraft(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          (e.currentTarget as HTMLInputElement).blur();
        } else if (e.key === 'Escape') {
          setDraft(value);
          (e.currentTarget as HTMLInputElement).blur();
        }
      }}
      onBlur={() => {
        const trimmed = draft.trim();
        if (trimmed !== value) {
          onCommit(trimmed);
        }
      }}
    />
  );
}

function DeleteProfilePopover({
  profile,
  disabled,
  onConfirm,
}: {
  profile: DeckProfile;
  disabled: boolean;
  onConfirm: () => void;
}) {
  const [open, setOpen] = useState(false);

  if (disabled) {
    return (
      <Button
        size="sm"
        variant="ghost"
        className="studio-danger-ghost studio-table-icon-btn"
        disabled
        aria-label={`Delete profile ${profile.name}`}
      >
        <Trash2 size={14} />
      </Button>
    );
  }

  return (
    <ExpressionScope level="essential">
      <Popover.Root open={open} onOpenChange={setOpen}>
        <Popover.Trigger
          render={
            <Button
              size="sm"
              variant="ghost"
              className="studio-danger-ghost studio-table-icon-btn"
              aria-label={`Delete profile ${profile.name}`}
              onClick={(e) => e.stopPropagation()}
            >
              <Trash2 size={14} />
            </Button>
          }
        />
        <Popover.Portal>
          <Popover.Positioner
            side="bottom"
            align="end"
            sideOffset={6}
            className="studio-select-over-dialog"
          >
            <Popover.Popup
              className="studio-confirm-popover"
              onClick={(e) => e.stopPropagation()}
            >
              <Popover.Title>Delete &ldquo;{profile.name}&rdquo;?</Popover.Title>
              <Popover.Description>
                Removes {profile.pages.length} page{profile.pages.length === 1 ? '' : 's'}. You can undo with Ctrl+Z.
              </Popover.Description>
              <div className="studio-confirm-actions">
                <Popover.Close
                  render={
                    <Button type="button" size="sm" variant="ghost">
                      Cancel
                    </Button>
                  }
                />
                <Button
                  type="button"
                  size="sm"
                  variant="destructive"
                  leftIcon={<Trash2 size={13} />}
                  onClick={() => {
                    setOpen(false);
                    onConfirm();
                  }}
                >
                  Delete
                </Button>
              </div>
            </Popover.Popup>
          </Popover.Positioner>
        </Popover.Portal>
      </Popover.Root>
    </ExpressionScope>
  );
}

export function ProfileManagerDialog({
  open,
  onOpenChange,
  profiles,
  templates,
  activeProfileId,
  variables,
  onCreateProfile,
  onCreateFromTemplate,
  onUpdateProfile,
  onDuplicateProfile,
  onDeleteProfile,
  onActivateProfile,
}: ProfileManagerDialogProps) {
  const [tab, setTab] = useState<'profiles' | 'templates' | 'gallery' | 'automation'>('profiles');
  const [newName, setNewName] = useState('');
  const [newApp, setNewApp] = useState('');
  const [creating, setCreating] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState('');
  const [pending, setPending] = useState<{ doc: unknown; description: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const inspect = async (file: File) => {
    setPending(null);
    setMessage('');
    try {
      if (file.size > 32 * 1024 * 1024) throw new Error('Maximum package size is 32 MiB.');
      const doc = JSON.parse(await file.text());
      if (doc?.format !== 'akp153-profile-v1' || !Array.isArray(doc.profile?.pages)) {
        throw new Error('Choose a Studio .akp153profile file.');
      }
      const dependencies = Array.isArray(doc.plugins) && doc.plugins.length ? ` / Plugins: ${doc.plugins.join(', ')}` : '';
      setPending({ doc, description: `${doc.profile.name} / ${doc.profile.pages.length} page(s) / ${Object.keys(doc.icons || {}).length} icon(s)${dependencies}` });
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Cannot read this file.');
    }
  };

  const importPending = async () => {
    if (!pending) return;
    setBusy(true);
    try {
      const result = await studioApi.importProfile(pending.doc);
      setMessage(`Imported ${result.name}. Choose Use to activate it.`);
      setPending(null);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Import failed');
    } finally {
      setBusy(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newName.trim() || 'New Profile';
    setCreating(true);
    try {
      await onCreateProfile(name, newApp.trim());
      setNewName('');
      setNewApp('');
    } finally {
      setCreating(false);
    }
  };

  const columns = useMemo<DataColumn<DeckProfile>[]>(
    () => [
      {
        key: 'name',
        header: 'Profile',
        sortable: true,
        render: (p) => (
          <InlineEditableCell
            key={`${p.id}-name-${p.name}`}
            value={p.name}
            placeholder="Profile name"
            ariaLabel={`Profile name for ${p.name}`}
            onCommit={(next) => {
              if (next) void onUpdateProfile(p.id, { name: next });
            }}
          />
        ),
      },
      {
        key: 'app_match',
        header: 'Auto-Switch App',
        sortable: true,
        render: (p) => (
          <InlineEditableCell
            key={`${p.id}-app-${p.app_match || ''}`}
            value={p.app_match || ''}
            placeholder="Optional .exe"
            mono
            ariaLabel={`Auto-switch app for ${p.name}`}
            onCommit={(next) => void onUpdateProfile(p.id, { app_match: next })}
          />
        ),
      },
      {
        key: 'pages',
        header: 'Pages',
        align: 'end',
        render: (p) => (
          <span className="studio-table-pages-count">{p.pages.length}</span>
        ),
      },
      {
        key: 'id',
        header: '',
        align: 'end',
        render: (p) => {
          const isActive = p.id === activeProfileId;
          return (
            <div className="studio-table-row-actions">
              {isActive ? (
                <Badge tone="success" size="sm" className="studio-active-badge">
                  <Check size={11} /> Active
                </Badge>
              ) : (
                <Button
                  type="button"
                  size="sm"
                  variant="neutral"
                  className="studio-table-use-btn"
                  onClick={(e) => {
                    e.stopPropagation();
                    void onActivateProfile(p.id);
                  }}
                >
                  Use
                </Button>
              )}
              <Button size="sm" variant="ghost" aria-label={`Export ${p.name}`}
                onClick={(e) => {
                  e.stopPropagation();
                  setMessage('');
                  void studioApi.exportProfile(p.id, p.name).catch((err) => setMessage(err.message));
                }}>Export</Button>
              <Button size="sm" variant="ghost" aria-label={`Duplicate ${p.name}`} disabled={busy}
                onClick={(e) => {
                  e.stopPropagation();
                  setBusy(true);
                  setMessage('');
                  void onDuplicateProfile(p.id).catch(err => setMessage(err.message)).finally(() => setBusy(false));
                }}>Duplicate</Button>
              <DeleteProfilePopover
                profile={p}
                disabled={profiles.length <= 1}
                onConfirm={() => void onDeleteProfile(p.id)}
              />
            </div>
          );
        },
      },
    ],
    [activeProfileId, busy, onDuplicateProfile, profiles.length, onActivateProfile, onDeleteProfile, onUpdateProfile],
  );

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Backdrop />
        <Dialog.Popup className="studio-dialog-popup studio-profiles-popup">
          <Dialog.Title>Profiles &amp; Templates</Dialog.Title>
          <Dialog.Description>
            Click any name or process cell (e.g. <code>code.exe</code>, <code>obs64.exe</code>) to edit inline.
          </Dialog.Description>

          {templates.length > 0 && (
            <div className="studio-settings-tabs-wrap">
              <LiquidTabs
                aria-label="Profiles manager tabs"
                className="studio-profile-tabs"
                value={tab}
                onValueChange={(v) => setTab(v as 'profiles' | 'templates' | 'gallery' | 'automation')}
                options={[
                  { value: 'profiles', label: `My Profiles (${profiles.length})`, icon: <Layers size={14} /> },
                  { value: 'automation', label: 'Automation' },
                  { value: 'gallery', label: 'Community', icon: <Sparkles size={14} /> },
                  { value: 'templates', label: 'Starter Templates', icon: <Sparkles size={14} /> },
                ]}
              />
            </div>
          )}

          {tab === 'automation' ? (
            <>
              <AutomationPanel profiles={profiles} activeProfileId={activeProfileId} variables={variables} />
              <Dialog.Actions>
                <Dialog.Close render={<Button type="button" variant="accent">Done</Button>} />
              </Dialog.Actions>
            </>
          ) : tab === 'gallery' ? (
            <>
              <ProfileGallery />
              <Dialog.Actions>
                <Dialog.Close render={<Button type="button" variant="accent">Done</Button>} />
              </Dialog.Actions>
            </>
          ) : tab === 'profiles' ? (
            <>
              <div className="studio-profiles-table-wrap">
                <DataTable
                  data={profiles}
                  columns={columns}
                  emptyText="No profiles yet."
                  className="studio-profiles-table"
                />
              </div>

              <Divider />

              <div className="params-stack">
                <input ref={input} hidden type="file" accept=".akp153profile,application/json"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = '';
                    if (file) void inspect(file);
                  }} />
                {pending ? <>
                  <Text size="sm">{pending.description}</Text>
                  <Text size="xs" tone="muted">Only import trusted profiles. They can run scripts and commands. Install required plugins separately.</Text>
                  <div className="studio-field-row">
                    <Button size="sm" disabled={busy} onClick={() => void importPending()}>Import as new profile</Button>
                    <Button size="sm" variant="ghost" disabled={busy} onClick={() => setPending(null)}>Cancel</Button>
                  </div>
                </> : <>
                  <Button size="sm" variant="neutral" onClick={() => input.current?.click()}>Import profile</Button>
                  <Text size="xs" tone="muted">Exports include icons and action settings. Check scripts, webhooks and plugin settings for secrets before sharing.</Text>
                </>}
                {message && <div role="status">{message}</div>}
              </div>

              <form onSubmit={handleCreate} className="studio-new-profile-form">
                <Text size="xs" weight="semibold" tone="muted">
                  CREATE BLANK PROFILE
                </Text>
                <div className="studio-field-row">
                  <FormField label="Profile Name">
                    <Input
                      value={newName}
                      placeholder="e.g. VS Code"
                      onChange={(e) => setNewName(e.target.value)}
                    />
                  </FormField>
                  <FormField label="Auto-Switch App">
                    <Input
                      value={newApp}
                      placeholder="e.g. code.exe"
                      onChange={(e) => setNewApp(e.target.value)}
                    />
                  </FormField>
                </div>
                <Dialog.Actions>
                  <Dialog.Close render={<Button type="button" variant="ghost">Done</Button>} />
                  <Button
                    type="submit"
                    variant="accent"
                    loading={creating}
                    leftIcon={<Plus size={15} />}
                  >
                    Create Profile
                  </Button>
                </Dialog.Actions>
              </form>
            </>
          ) : (
            <>
              <div className="studio-template-section" style={{ marginTop: 14 }}>
                <Text size="xs" weight="semibold" tone="muted">
                  1-CLICK STARTER TEMPLATES
                </Text>
                <div className="studio-template-grid">
                  {templates.map((tpl) => (
                    <button
                      key={tpl.id}
                      type="button"
                      className="studio-template-card"
                      onClick={() => void onCreateFromTemplate(tpl.id)}
                    >
                      <div className="studio-template-head">
                        <Sparkles size={14} />
                        <span>{tpl.name}</span>
                      </div>
                      <span className="studio-template-desc">{tpl.description}</span>
                    </button>
                  ))}
                </div>
              </div>

              <Dialog.Actions>
                <Dialog.Close render={<Button type="button" variant="accent">Done</Button>} />
              </Dialog.Actions>
            </>
          )}
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
