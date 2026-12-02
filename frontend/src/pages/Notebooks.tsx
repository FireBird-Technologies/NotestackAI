import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { docsApi, notebooksApi } from "@notestack/shared/endpoints";
import type { Doc, NotebookSummary } from "@notestack/shared/types";
import { DocPicker } from "../components/DocPicker";
import { PlanetIcon } from "../components/icons/Icons";
import { ConfirmDeleteModal, errorMessage, formatDate, Loading, Modal, PageHeader } from "../components/ui";

/** New notebook: the post picker is open by default; typing a topic can instead find and pre-select matching posts. */
export function NewNotebookModal({ onClose, initialDocs = [] }: { onClose: () => void; initialDocs?: string[] }) {
  const [topic, setTopic] = useState("");
  const [matches, setMatches] = useState<Doc[]>([]);
  const [selected, setSelected] = useState<string[]>(initialDocs);
  const [manual, setManual] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (manual || topic.trim().length < 2) {
      if (!manual) setMatches([]);
      return;
    }
    const t = setTimeout(async () => {
      const page = await docsApi.list({ q: topic.trim(), limit: 50 });
      const found = page.items.filter((d) => !d.locked);
      setMatches(found);
      setSelected(found.map((d) => d.id));
    }, 250);
    return () => clearTimeout(t);
  }, [topic, manual]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const nb = await notebooksApi.create(topic.trim() || "Untitled notebook", selected);
      navigate(`/app/notebooks/${nb.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Modal title="New notebook" onClose={onClose} wide>
      <form onSubmit={submit} className="stack">
        <label className="field">
          <span>What is it about?</span>
          <input className="input" autoFocus value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Pricing, paid tiers, 2024 essays..." />
        </label>
        {manual ? (
          <DocPicker selected={selected} onChange={setSelected} />
        ) : (
          <>
            {topic.trim().length >= 2 && (
              <p className="muted small">
                {matches.length ? `${matches.length} posts mention it. Untick any that do not belong.` : "No posts mention that yet."}
              </p>
            )}
            {matches.length > 0 && (
              <ul className="picker-list nb-matches">
                {matches.map((d) => (
                  <li key={d.id}>
                    <label className={`picker-row${selected.includes(d.id) ? " on" : ""}`}>
                      <input
                        type="checkbox"
                        checked={selected.includes(d.id)}
                        onChange={(e) => setSelected(e.target.checked ? [...selected, d.id] : selected.filter((x) => x !== d.id))}
                      />
                      <span className="picker-title">{d.title}</span>
                      <span className="mono muted picker-meta">{formatDate(d.published_at)}</span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        {error && <p className="error-text">{error}</p>}
        <div className="row between">
          <button type="button" className="link-btn small" onClick={() => setManual(!manual)}>
            {manual ? "Hide posts" : "Show posts"}
          </button>
          <button className="btn btn-primary" disabled={busy || !selected.length}>
            {busy ? "Creating..." : `Create with ${selected.length} posts`}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function CardMenu({ title, onRename, onDelete }: { title: string; onRename: () => void; onDelete: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  return (
    <div className="card-menu">
      <button type="button" className="icon-btn" aria-label="Notebook options" aria-expanded={open} onClick={() => setOpen(!open)}>
        ⋯
      </button>
      {open && (
        <div className="card-menu-list" onMouseLeave={() => setOpen(false)}>
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              onRename();
            }}
          >
            Rename
          </button>
          <button
            type="button"
            className="danger"
            onClick={() => {
              setOpen(false);
              setDeleting(true);
            }}
          >
            Delete
          </button>
        </div>
      )}
      {deleting && (
        <ConfirmDeleteModal heading="Delete notebook?" name={title} onCancel={() => setDeleting(false)} onConfirm={onDelete} />
      )}
    </div>
  );
}

export default function Notebooks() {
  const [notebooks, setNotebooks] = useState<NotebookSummary[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [name, setName] = useState("");

  // The archive ("All posts") always comes first; the rest keep the order the API gives them.
  const load = useCallback(
    () => notebooksApi.list().then((list) => setNotebooks([...list].sort((a, b) => Number(b.is_archive) - Number(a.is_archive)))),
    [],
  );
  useEffect(() => {
    // "All posts" always exists, so asking the whole archive never needs setup.
    notebooksApi.archive().finally(load);
  }, [load]);

  return (
    <div className="page-wrap">
      <PageHeader eyebrow="Notebooks" title="Research notebooks">
        <button className="btn btn-primary" onClick={() => setCreating(true)}>
          New notebook
        </button>
      </PageHeader>
      {!notebooks && <Loading center="page" />}
      <section className="nb-grid">
        {notebooks?.map((n) => (
          <article key={n.id} className={`card nb-card${n.is_archive ? " nb-archive" : ""}`}>
            {renaming === n.id ? (
              <form
                className="inline-form"
                onSubmit={async (e) => {
                  e.preventDefault();
                  await notebooksApi.update(n.id, { title: name });
                  setRenaming(null);
                  load();
                }}
              >
                <input
                  className="input input-sm"
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  onKeyDown={(e) => e.key === "Escape" && setRenaming(null)}
                  aria-label="Notebook title"
                />
                <button className="btn btn-small btn-primary">Save</button>
                <button type="button" className="btn btn-small" onClick={() => setRenaming(null)}>
                  Cancel
                </button>
              </form>
            ) : (
              <Link to={`/app/notebooks/${n.id}`} className="nb-card-link">
                {n.is_archive && <PlanetIcon size={26} />}
                <h3>{n.title}</h3>
                {(n.description || n.summary) && <p className="muted clamp-3">{n.description || n.summary}</p>}
                <p className="mono muted">
                  {n.document_count} posts
                  {n.chat_count ? ` · ${n.chat_count} chats` : ""}
                  {n.artifact_count ? ` · ${n.artifact_count} made` : ""} · {formatDate(n.updated_at)}
                </p>
              </Link>
            )}
            {!n.is_archive && renaming !== n.id && (
              <CardMenu
                title={n.title}
                onRename={() => {
                  setRenaming(n.id);
                  setName(n.title);
                }}
                onDelete={async () => {
                  await notebooksApi.remove(n.id);
                  load();
                }}
              />
            )}
          </article>
        ))}
      </section>
      {creating && <NewNotebookModal onClose={() => setCreating(false)} />}
    </div>
  );
}
