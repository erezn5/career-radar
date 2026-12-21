"use client";

import Link from "next/link";
import { Briefcase, FileUp, Plus } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";
import {
  categories,
  cvDraft,
  levels,
  maxProfileEntry,
  maxProfileItems,
  maxProfileRoles,
  profileData,
  profileFields,
  profileView,
  workArrangements,
  type CvDraft,
  type ProfileData,
  type ProfileView,
} from "../../lib/contracts";
import { strings } from "../../lib/i18n";
import { profileCopy } from "../../lib/profile-copy";
import type { Locale } from "../../lib/search";

const endpoint = "/api/career-profile";
const emptyRole = { title: "", employer: null, start: null, end: null };
type Role = ProfileData["roles"][number];
type EditableRole = Role & { key: number };
type TextFields = Record<(typeof profileFields)[number], string>;
type Copy = ReturnType<typeof profileCopy>;
type Notice =
  | "invalid"
  | "invalid_file"
  | "file_too_large"
  | "invalid_document"
  | "unsafe_document"
  | "document_limits"
  | "no_text"
  | "upload_timeout"
  | "parser_busy"
  | "profile_changed"
  | "unavailable"
  | "expired"
  | "saved"
  | "deleted";

const errors: Partial<Record<string, Notice>> = {
  file_too_large: "file_too_large",
  unsupported_type: "invalid_file",
  invalid_document: "invalid_document",
  unsafe_document: "unsafe_document",
  document_limits: "document_limits",
  no_text: "no_text",
  upload_timeout: "upload_timeout",
  parser_busy: "parser_busy",
  profile_changed: "profile_changed",
  invalid_profile: "invalid",
};

async function noticeFor(response: Response): Promise<Notice> {
  if (response.status === 401) return "expired";
  const data = await response.json().catch(() => null);
  return typeof data?.detail === "string" && Object.hasOwn(errors, data.detail)
    ? (errors[data.detail] ?? "unavailable")
    : "unavailable";
}

function textFields(facts: CvDraft["facts"]): TextFields {
  return {
    skills: facts.skills.join("\n"),
    leadership: facts.leadership.join("\n"),
    education: facts.education.join("\n"),
    certifications: facts.certifications.join("\n"),
    languages: facts.languages.join("\n"),
    achievements: facts.achievements.join("\n"),
  };
}

function RoleFields({
  role,
  index,
  copy,
  update,
  remove,
}: {
  role: Role;
  index: number;
  copy: Copy;
  update: (next: Role) => void;
  remove: () => void;
}) {
  return (
    <fieldset className="workspace-choices profile-role">
      <legend>
        {copy.role} {index + 1}
      </legend>
      <label className="field">
        {copy.title}
        <input
          required
          dir="auto"
          maxLength={maxProfileEntry}
          value={role.title}
          onChange={(event) => update({ ...role, title: event.target.value })}
        />
      </label>
      <label className="field">
        {copy.employer}
        <input
          dir="auto"
          maxLength={maxProfileEntry}
          value={role.employer ?? ""}
          onChange={(event) =>
            update({ ...role, employer: event.target.value || null })
          }
        />
      </label>
      <label className="field">
        {copy.start}
        <input
          dir="ltr"
          maxLength={7}
          value={role.start ?? ""}
          onChange={(event) =>
            update({ ...role, start: event.target.value || null })
          }
        />
      </label>
      <label className="field">
        {copy.end}
        <input
          dir="ltr"
          maxLength={7}
          disabled={role.end === "present"}
          value={role.end === "present" ? "" : (role.end ?? "")}
          onChange={(event) =>
            update({ ...role, end: event.target.value || null })
          }
        />
      </label>
      <label>
        <input
          type="checkbox"
          checked={role.end === "present"}
          onChange={(event) =>
            update({ ...role, end: event.target.checked ? "present" : null })
          }
        />{" "}
        {copy.current}
      </label>
      <button className="button secondary" type="button" onClick={remove}>
        {copy.removeRole}
      </button>
    </fieldset>
  );
}

export function CareerProfileForm({
  locale,
  initial,
  canUpload = true,
}: {
  locale: Locale;
  initial: ProfileView;
  canUpload?: boolean;
}) {
  const copy = profileCopy(locale);
  const t = strings(locale);
  const cvFileId = useId();
  const nextKey = useRef(initial.profile.roles.length);
  const [saved, setSaved] = useState(initial);
  const [roles, setRoles] = useState<EditableRole[]>(
    initial.profile.roles.map((role, key) => ({ ...role, key })),
  );
  const [fields, setFields] = useState(() => textFields(initial.profile));
  const [labels, setLabels] = useState(initial.profile.labels);
  const [availability, setAvailability] = useState(
    initial.profile.work_availability,
  );
  const [draft, setDraft] = useState<CvDraft | null>(null);
  const [busy, setBusy] = useState<"extract" | "save" | "delete" | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [noticeArea, setNoticeArea] = useState<"upload" | "edit">("upload");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [selectedFile, setSelectedFile] = useState("");

  function edit(facts: CvDraft["facts"], nextLabels: ProfileData["labels"]) {
    setRoles(facts.roles.map((role) => ({ ...role, key: nextKey.current++ })));
    setFields(textFields(facts));
    setLabels(nextLabels);
  }

  async function extract(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("cv");
    setNoticeArea("upload");
    setNotice(null);
    if (
      !(file instanceof File) ||
      file.size === 0 ||
      !/\.(pdf|docx)$/i.test(file.name)
    ) {
      setNotice("invalid_file");
      return;
    }
    if (file.size > saved.max_upload_bytes) {
      setNotice("file_too_large");
      return;
    }
    const type = /\.pdf$/i.test(file.name)
      ? "application/pdf"
      : "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    setBusy("extract");
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": type },
        body: file,
        cache: "no-store",
      });
      if (!response.ok) {
        setNotice(await noticeFor(response));
        return;
      }
      const preview = cvDraft.parse(await response.json());
      setDraft(preview);
      edit(preview.facts, { categories: [], seniority: null });
    } catch {
      setNotice("unavailable");
    } finally {
      form.reset();
      setSelectedFile("");
      setBusy(null);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNoticeArea("edit");
    setNotice(null);
    const parsed = profileData.safeParse({
      ...Object.fromEntries(
        profileFields.map((field) => [
          field,
          fields[field]
            .split("\n")
            .map((item) => item.trim())
            .filter(Boolean),
        ]),
      ),
      roles: roles.map(({ title, employer, start, end }) => ({
        title,
        employer: employer?.trim() || null,
        start,
        end,
      })),
      labels,
      work_availability: availability,
    });
    if (!parsed.success) {
      setNotice("invalid");
      return;
    }
    setBusy("save");
    try {
      const response = await fetch(endpoint, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          revision: saved.revision,
          profile: parsed.data,
        }),
        cache: "no-store",
      });
      if (!response.ok) {
        setNotice(await noticeFor(response));
        return;
      }
      const view = profileView.parse(await response.json());
      setSaved(view);
      setDraft(null);
      setNotice("saved");
    } catch {
      setNotice("unavailable");
    } finally {
      setBusy(null);
    }
  }

  async function remove() {
    if (!saved.revision) return;
    setNoticeArea("edit");
    setBusy("delete");
    setNotice(null);
    try {
      const response = await fetch(endpoint, {
        method: "DELETE",
        headers: { "X-Profile-Revision": saved.revision },
        cache: "no-store",
      });
      if (!response.ok) {
        setNotice(await noticeFor(response));
        return;
      }
      const empty: ProfileData = {
        roles: [],
        skills: [],
        leadership: [],
        education: [],
        certifications: [],
        languages: [],
        achievements: [],
        labels: { categories: [], seniority: null },
        work_availability: {},
      };
      setSaved({ ...saved, revision: null, profile: empty });
      edit(empty, empty.labels);
      setAvailability({});
      setDraft(null);
      setConfirmDelete(false);
      setNotice("deleted");
    } catch {
      setNotice("unavailable");
    } finally {
      setBusy(null);
    }
  }

  const success = notice === "saved" || notice === "deleted";
  const error = notice && !success && (
    <p role="alert">
      {copy[notice]}{" "}
      {notice === "profile_changed" && (
        <a href={`/${locale}/career-profile`}>{copy.reload}</a>
      )}
      {notice === "expired" && (
        <Link href={`/${locale}/sign-in?destination=career-profile`}>
          {t.signIn}
        </Link>
      )}
    </p>
  );
  return (
    <div className="profile-studio">
      {canUpload && (
        <section
          className="card workspace-card profile-upload"
          aria-labelledby="cv-upload-title"
        >
          <h2 className="form-panel-title" id="cv-upload-title">
            <FileUp size={21} aria-hidden="true" />
            {copy.upload}
          </h2>
          <p>{copy.help}</p>
          <form className="workspace-form" onSubmit={extract}>
            <label className="field cv-file-field" htmlFor={cvFileId}>
              <span>{copy.file}</span>
              <span className="cv-file-dropzone">
                <FileUp size={24} aria-hidden="true" />
                <span className="cv-file-prompt">{copy.chooseFile}</span>
                <span className="cv-file-name" aria-live="polite" dir="auto">
                  {selectedFile || copy.noFileSelected}
                </span>
                <input
                  id={cvFileId}
                  className="cv-file-input"
                  type="file"
                  name="cv"
                  accept=".pdf,.docx"
                  required
                  aria-describedby="cv-size"
                  disabled={busy !== null}
                  onChange={(event) =>
                    setSelectedFile(event.currentTarget.files?.[0]?.name ?? "")
                  }
                />
              </span>
            </label>
            <p className="muted" id="cv-size">
              {copy.limit}{" "}
              <bdi>
                {new Intl.NumberFormat(locale, {
                  style: "unit",
                  unit: "megabyte",
                  maximumFractionDigits: 2,
                }).format(saved.max_upload_bytes / 1024 ** 2)}
              </bdi>
            </p>
            <div>
              <button
                type="submit"
                className="button secondary"
                disabled={busy !== null}
              >
                {copy.extract}
              </button>
            </div>
          </form>
          {busy === "extract" && <p role="status">{copy.extracting}</p>}
          {draft && (
            <div className="profile-review">
              <p role="status">
                {copy.review}
                {draft.incomplete && <> {copy.incomplete}</>}
              </p>
              {(draft.suggested.categories.length > 0 ||
                draft.suggested.seniority) && (
                <p>
                  {copy.suggestions}
                  {" · "}
                  {[
                    ...draft.suggested.categories.map(
                      (category) => t.categoryLabels[category],
                    ),
                    ...(draft.suggested.seniority
                      ? [t.levelLabels[draft.suggested.seniority]]
                      : []),
                  ].join(", ")}{" "}
                  <button
                    type="button"
                    className="button secondary"
                    disabled={busy !== null}
                    onClick={() => setLabels(draft.suggested)}
                  >
                    {copy.useSuggestions}
                  </button>
                </p>
              )}
              <button
                type="button"
                className="button secondary"
                disabled={busy !== null}
                onClick={() => {
                  edit(saved.profile, saved.profile.labels);
                  setAvailability(saved.profile.work_availability);
                  setDraft(null);
                  setNotice(null);
                }}
              >
                {copy.discard}
              </button>
            </div>
          )}
          {noticeArea === "upload" && error}
        </section>
      )}
      <section
        className="card workspace-card profile-editor"
        aria-labelledby="profile-edit-title"
      >
        <h2 className="form-panel-title" id="profile-edit-title">
          <Briefcase size={21} aria-hidden="true" />
          {copy.edit}
        </h2>
        <form onSubmit={save} className="workspace-form">
          <fieldset className="profile-edit" disabled={busy !== null}>
            <h3>{copy.roles}</h3>
            {roles.map(({ key, ...role }, index) => (
              <RoleFields
                key={key}
                role={role}
                index={index}
                copy={copy}
                update={(updated) =>
                  setRoles(
                    roles.map((item) =>
                      item.key === key ? { ...updated, key } : item,
                    ),
                  )
                }
                remove={() =>
                  setRoles(roles.filter((item) => item.key !== key))
                }
              />
            ))}
            <div>
              <button
                className="button secondary"
                type="button"
                disabled={roles.length >= maxProfileRoles}
                onClick={() =>
                  setRoles([...roles, { ...emptyRole, key: nextKey.current++ }])
                }
              >
                <Plus size={17} aria-hidden="true" />
                {copy.addRole}
              </button>
            </div>
            <p className="muted" id="profile-entries">
              {copy.entries}
            </p>
            <div className="profile-fields">
              {profileFields.map((field) => (
                <label className="field" key={field}>
                  {copy[field]}
                  <textarea
                    rows={3}
                    dir="auto"
                    value={fields[field]}
                    aria-describedby="profile-entries"
                    maxLength={maxProfileItems * (maxProfileEntry + 1)}
                    onChange={(event) =>
                      setFields({ ...fields, [field]: event.target.value })
                    }
                  />
                </label>
              ))}
            </div>
            <fieldset className="workspace-choices">
              <legend>{copy.categories}</legend>
              {categories.map((category) => (
                <label key={category}>
                  <input
                    type="checkbox"
                    checked={labels.categories.includes(category)}
                    onChange={(event) =>
                      setLabels({
                        ...labels,
                        categories: event.target.checked
                          ? [...labels.categories, category]
                          : labels.categories.filter(
                              (value) => value !== category,
                            ),
                      })
                    }
                  />{" "}
                  {t.categoryLabels[category]}
                </label>
              ))}
            </fieldset>
            <label className="field">
              {copy.seniority}
              <select
                value={labels.seniority ?? ""}
                onChange={(event) =>
                  setLabels({
                    ...labels,
                    seniority:
                      levels.find((level) => level === event.target.value) ??
                      null,
                  })
                }
              >
                <option value="">{copy.unknown}</option>
                {levels.map((level) => (
                  <option key={level} value={level}>
                    {t.levelLabels[level]}
                  </option>
                ))}
              </select>
            </label>
            <details className="workspace-choices">
              <summary>{copy.availability}</summary>
              <p>{copy.availabilityHelp}</p>
              <div className="profile-fields">
                {workArrangements.map((arrangement) => (
                  <div className="field" key={arrangement}>
                    <label htmlFor={`profile-availability-${arrangement}`}>
                      {t.arrangementLabels[arrangement]}
                    </label>
                    <select
                      id={`profile-availability-${arrangement}`}
                      value={availability[arrangement] ?? ""}
                      onChange={(event) => {
                        const value = event.target.value;
                        const next = { ...availability };
                        if (value === "available" || value === "unavailable")
                          next[arrangement] = value;
                        else delete next[arrangement];
                        setAvailability(next);
                      }}
                    >
                      <option value="">{copy.unspecified}</option>
                      <option value="available">{copy.available}</option>
                      <option value="unavailable">
                        {copy.unavailableWork}
                      </option>
                    </select>
                  </div>
                ))}
              </div>
            </details>
            <div>
              <button type="submit" className="button primary">
                {busy === "save" ? t.workspaceSaving : copy.save}
              </button>
            </div>
          </fieldset>
        </form>
        {noticeArea === "edit" && error}
        {notice && success && <p role="status">{copy[notice]}</p>}
        {saved.revision &&
          (confirmDelete ? (
            <div className="profile-delete">
              <p>{copy.confirmDelete}</p>
              <button
                className="button secondary"
                type="button"
                disabled={busy !== null}
                onClick={remove}
              >
                {copy.delete}
              </button>{" "}
              <button
                className="button secondary"
                type="button"
                disabled={busy !== null}
                onClick={() => setConfirmDelete(false)}
              >
                {copy.cancel}
              </button>
            </div>
          ) : (
            <button
              className="button secondary profile-delete"
              type="button"
              disabled={busy !== null}
              onClick={() => setConfirmDelete(true)}
            >
              {copy.delete}
            </button>
          ))}
        <p className="muted">
          {copy.preferencesHint}{" "}
          <Link href={`/${locale}/preferences`}>{t.preferences}</Link>
        </p>
      </section>
    </div>
  );
}
