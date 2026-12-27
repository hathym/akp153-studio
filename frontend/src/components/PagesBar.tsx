import { useState } from 'react';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import {
  Button,
  ConfirmationPopover,
  Input,
  LiquidTabs,
  Popover,
} from '@mercuryui/ui';
import type { DeckPage } from '../types/studio';

interface PagesBarProps {
  pages: DeckPage[];
  activePageIndex: number;
  onActivatePage: (idx: number) => void;
  onBulkEdit: () => void;
  onAddPage: () => void;
  onRenamePage: (idx: number, name: string) => void;
  onDeletePage: (idx: number) => void;
}

export function PagesBar({
  pages,
  activePageIndex,
  onActivatePage,
  onBulkEdit,
  onAddPage,
  onRenamePage,
  onDeletePage,
}: PagesBarProps) {
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameDraft, setRenameDraft] = useState('');

  const currentPage = pages[activePageIndex] || pages[0];
  const canDelete = pages.length > 1;

  const openRename = (open: boolean) => {
    if (open && currentPage) {
      setRenameDraft(currentPage.name);
    }
    setRenameOpen(open);
  };

  const commitRename = () => {
    const trimmed = renameDraft.trim();
    if (trimmed) {
      onRenamePage(activePageIndex, trimmed);
    }
    setRenameOpen(false);
  };

  return (
    <div className="studio-pages-bar">
      <div className="studio-pages-tabs-wrap">
        <LiquidTabs
          aria-label="Deck pages"
          value={String(activePageIndex)}
          onValueChange={(val) => onActivatePage(Number(val))}
          options={pages.map((pg, idx) => ({
            value: String(idx),
            label: pg.name,
          }))}
        />
      </div>

      <div className="studio-pages-actions">
        <Button size="sm" variant="neutral" onClick={onBulkEdit}>Bulk edit</Button>
        <Button
          variant="neutral"
          size="sm"
          leftIcon={<Plus size={14} />}
          onClick={onAddPage}
        >
          Page
        </Button>

        <Popover.Root open={renameOpen} onOpenChange={openRename}>
          <Popover.Trigger
            render={
              <Button variant="ghost" size="sm" leftIcon={<Pencil size={13} />}>
                Rename
              </Button>
            }
          />
          <Popover.Portal>
            <Popover.Positioner side="bottom" align="end" sideOffset={8}>
              <Popover.Popup className="studio-rename-popover">
                <Popover.Title>Rename Page</Popover.Title>
                <form
                  className="studio-rename-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    commitRename();
                  }}
                >
                  <Input
                    value={renameDraft}
                    onChange={(e) => setRenameDraft(e.target.value)}
                    placeholder="Page name"
                    autoFocus
                    maxLength={28}
                  />
                  <div className="studio-rename-actions">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setRenameOpen(false)}
                    >
                      Cancel
                    </Button>
                    <Button type="submit" variant="accent" size="sm">
                      Save
                    </Button>
                  </div>
                </form>
              </Popover.Popup>
            </Popover.Positioner>
          </Popover.Portal>
        </Popover.Root>

        {canDelete ? (
          <ConfirmationPopover
            title={`Delete "${currentPage?.name}"?`}
            description="All key assignments on this page will be removed."
            confirmLabel="Delete Page"
            tone="danger"
            onConfirm={() => onDeletePage(activePageIndex)}
            trigger={
              <Button
                variant="ghost"
                size="sm"
                leftIcon={<Trash2 size={13} />}
                className="studio-danger-ghost"
              >
                Delete
              </Button>
            }
          />
        ) : (
          <Button
            variant="ghost"
            size="sm"
            leftIcon={<Trash2 size={13} />}
            disabled
            className="studio-danger-ghost"
          >
            Delete
          </Button>
        )}
      </div>
    </div>
  );
}
