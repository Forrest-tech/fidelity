import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Alert, Breadcrumb, Button, Divider, Empty, Input, Modal, Spin, Tabs } from "antd";
import { FolderOutlined, RightOutlined } from "@ant-design/icons";
import { api } from "../net/client";

interface LinkInfo {
  link: string;
  name: string;
  in_account: boolean;
  path: string | null;
  files: number;
  supported: number;
  size_mb: number;
  complete: boolean;
  /** a folder of this computer (read through a read-only mount) */
  local?: boolean;
}

/** The server answers "code: message"; a known code is shown in the person's language. */
const LINK_ERRORS = ["not_link", "file_link", "no_rlkey", "not_connected", "gone", "list_failed", "not_local", "not_shared", "drive_unsupported"];
function linkError(t: (k: string) => string, msg: string) {
  const code = msg.split(":")[0].trim();
  return LINK_ERRORS.includes(code) ? t(`pages.distill.link.err.${code}`) : msg;
}

interface LocalListing {
  path: string;
  /** the allowed folder this one is in: the path bar starts there */
  root: string;
  parent: string | null;
  folders: { name: string; path: string }[];
}

/** This computer's folders, one level at a time (read-only): choosing one checks it like a pasted path. */
function LocalBrowser({ onChoose }: { onChoose: (path: string) => void }) {
  const { t } = useTranslation();
  const [path, setPath] = useState("");
  const list = useQuery({
    queryKey: ["local-folders", path],
    queryFn: () => api<LocalListing>(`/folders/local?path=${encodeURIComponent(path)}`),
    retry: false,
  });
  const d = list.data;
  return (
    <div className="fx-stack" style={{ gap: 6 }} aria-label={t("pages.distill.link.browseLocal")}>
      <div className="fx-row fx-wrap" style={{ gap: 6, alignItems: "center" }}>
        <Breadcrumb
          items={[
            { title: <a onClick={() => setPath("")}>{t("pages.distill.thisComputer")}</a> },
            ...(d?.root ? [{ title: <a onClick={() => setPath(d.root)}>{d.root}</a> }] : []),
            ...(d?.path && d.root ? d.path.slice(d.root.length).split("/").filter(Boolean).map((part, i, all) => ({
              title: <a onClick={() => setPath(d.root + "/" + all.slice(0, i + 1).join("/"))}>{part}</a>,
            })) : []),
          ]}
        />
        <span className="fx-sp" />
        {d?.path && <Button size="small" type="primary" onClick={() => onChoose(d.path)}>{t("pages.distill.link.chooseThis")}</Button>}
      </div>
      {list.isLoading && <Spin size="small" />}
      {list.isError && <Alert type="error" showIcon title={linkError(t, (list.error as Error).message)} />}
      {d && (
        d.folders.length ? (
          <ul className="fx-folderlist" style={{ listStyle: "none", margin: 0, padding: 0, maxHeight: 220, overflowY: "auto" }}>
            {d.folders.map((f) => (
              <li key={f.path}>
                <button type="button" className="fx-a" style={{ display: "flex", alignItems: "center", gap: 6, padding: "4px 2px", fontSize: 13 }}
                  onClick={() => setPath(f.path)}>
                  <FolderOutlined /> {f.name} <RightOutlined style={{ fontSize: 10 }} />
                </button>
              </li>
            ))}
          </ul>
        ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t("pages.distill.link.noSubfolders")} />
      )}
    </div>
  );
}

/** A shared link from someone else's Dropbox, or a folder of this computer: checked (read-only) before it is used as
 * the input. A folder of this computer can also be chosen by browsing. */
function SharedLink({ initial, onPick, local = false }: { initial: string; onPick: (link: string) => void; local?: boolean }) {
  const { t } = useTranslation();
  const [url, setUrl] = useState(local ? (initial.startsWith("/") ? initial : "") : (initial.startsWith("http") ? initial : ""));
  const [asked, setAsked] = useState("");
  const check = useQuery({
    queryKey: ["shared-link", asked],
    queryFn: () => api<LinkInfo>(`/folders/link?url=${encodeURIComponent(asked)}`),
    enabled: !!asked,
    retry: false,
  });
  const info = check.data;
  return (
    <div className="fx-stack" style={{ gap: 6 }}>
      <label className="fx-tiny fx-muted" htmlFor="shared-link">{t(local ? "pages.distill.link.hintLocal" : "pages.distill.link.hint")}</label>
      <Input.Search
        id="shared-link"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        onSearch={(v) => setAsked(v.trim())}
        enterButton={t("pages.distill.link.check")}
        placeholder={t(local ? "pages.distill.link.placeholderLocal" : "pages.distill.link.placeholder")}
        loading={check.isFetching}
        allowClear
      />
      {local && <LocalBrowser onChoose={(p) => { setUrl(p); setAsked(p); }} />}
      {check.isFetching && <div className="fx-tiny fx-muted">{t("pages.distill.link.counting")}</div>}
      {check.isError && <Alert type="error" showIcon title={linkError(t, (check.error as Error).message)} />}
      {info && !check.isFetching && (
        <Alert
          type="success"
          showIcon
          title={t("pages.distill.link.found", { name: info.name })}
          description={
            <>
              <div>{t(info.complete ? "pages.distill.link.counts" : "pages.distill.link.countsAtLeast", { files: info.files, supported: info.supported, mb: info.size_mb })}</div>
              <div className="fx-tiny fx-muted">{info.local ? t("pages.distill.link.local", { path: info.link })
                : info.in_account ? t("pages.distill.link.inAccount", { path: info.path }) : t("pages.distill.link.external")}</div>
              <Button type="primary" size="small" style={{ marginTop: 6 }} onClick={() => onPick(info.link)}>{t(info.local ? "pages.distill.link.useFolder" : "pages.distill.link.use")}</Button>
            </>
          }
        />
      )}
    </div>
  );
}

interface Listing {
  path: string;
  folders: { name: string; path: string }[];
}

/** The folder a typed value points into, when it is a path in the account (links are browsed from the top). */
const startAt = (v: string) => (v.trim().startsWith("/") ? v.trim().replace(/\/+$/, "") || "/" : "/");

/** Browse the connected Dropbox account one level at a time and pick a folder. */
export function DropboxFolderPicker({
  open,
  title,
  value,
  warn,
  allowLink,
  allowNew,
  onPick,
  onClose,
}: {
  open: boolean;
  title: string;
  value: string;
  /** a reason the folder shown cannot be chosen, if any */
  warn?: (path: string) => string | null;
  /** the input may also be a shared link from another Dropbox account (the output never: it must be writable) */
  allowLink?: boolean;
  /** the output may be a new folder: it is made by the first publish */
  allowNew?: boolean;
  onPick: (path: string) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [path, setPath] = useState(startAt(value));
  const [newName, setNewName] = useState("");
  // an input is a folder of this computer or a cloud folder: two tabs, opened on the one the current value is in
  const [tab, setTab] = useState<"local" | "cloud">(value.trim().startsWith("/Users/") || value.trim().startsWith("/home/") ? "local" : "cloud");
  useEffect(() => {
    if (open) setPath(startAt(value));
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = useQuery({
    queryKey: ["folders", path],
    queryFn: () => api<Listing>(`/folders?path=${encodeURIComponent(path)}`),
    enabled: open,
    retry: false,
  });
  // a typed folder that does not exist: start from the top instead of showing an error
  useEffect(() => {
    if (list.isError && path !== "/" && path === startAt(value)) setPath("/");
  }, [list.isError]); // eslint-disable-line react-hooks/exhaustive-deps

  const shown = list.data?.path ?? path;
  const parts = shown.split("/").filter(Boolean);
  const problem = shown !== "/" && warn ? warn(shown) : null;
  return (
    <Modal
      open={open}
      title={title}
      onCancel={onClose}
      destroyOnHidden
      footer={[
        <Button key="c" onClick={onClose}>{t("pages.distill.cancel")}</Button>,
        // a folder of this computer is chosen in its own tab, which has its own button
        ...(allowLink && tab === "local" ? [] : [
          <Button key="ok" type="primary" disabled={shown === "/" || !!problem || !list.data} onClick={() => onPick(shown)}>
            {t("pages.distill.pickThis")}
          </Button>,
        ]),
      ]}
    >
      {allowLink && (
        <Tabs
          activeKey={tab}
          onChange={(k) => setTab(k as "local" | "cloud")}
          items={[
            { key: "local", label: t("pages.distill.tab.local") },
            { key: "cloud", label: t("pages.distill.tab.cloud") },
          ]}
        />
      )}
      {allowLink && tab === "local" && <SharedLink local initial={value} onPick={onPick} />}
      {allowLink && tab === "cloud" && (
        <>
          <SharedLink initial={value} onPick={onPick} />
          <Divider plain style={{ margin: "12px 0" }}>{t("pages.distill.link.orBrowse")}</Divider>
        </>
      )}
      {(!allowLink || tab === "cloud") && <>
      <Breadcrumb
        style={{ marginBottom: 8 }}
        items={[
          { title: <a onClick={() => setPath("/")}>Dropbox</a> },
          ...parts.map((p, i) => ({
            title: i === parts.length - 1 ? <strong>{p}</strong> : <a onClick={() => setPath("/" + parts.slice(0, i + 1).join("/"))}>{p}</a>,
          })),
        ]}
      />
      {problem && <Alert type="warning" showIcon title={problem} style={{ marginBottom: 8 }} />}
      {list.isError && <Alert type="error" showIcon title={(list.error as Error).message} />}
      <div style={{ height: 320, overflow: "auto", border: "1px solid var(--ant-color-border-secondary)", borderRadius: 6 }}>
        {list.isLoading ? (
          <div style={{ padding: 24, textAlign: "center" }}>
            <Spin />
          </div>
        ) : list.data && !list.data.folders.length ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t("pages.distill.noSubfolders")} />
        ) : (
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {(list.data?.folders ?? []).map((f) => (
              <li key={f.path} style={{ borderBottom: "1px solid var(--ant-color-border-secondary)" }}>
                <Button
                  type="text"
                  block
                  style={{ justifyContent: "flex-start", height: 36 }}
                  icon={<FolderOutlined />}
                  onClick={() => setPath(f.path)}
                >
                  <span style={{ flex: 1, textAlign: "start", overflow: "hidden", textOverflow: "ellipsis" }}>{f.name}</span>
                  <RightOutlined style={{ fontSize: 10, opacity: 0.5 }} />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {allowNew && list.data && (
        <div style={{ marginTop: 10 }}>
          <label className="fx-tiny fx-muted" htmlFor="new-folder">{t("pages.distill.newFolder.label", { where: shown })}</label>
          <Input.Search
            id="new-folder"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            enterButton={t("pages.distill.newFolder.use")}
            placeholder={t("pages.distill.newFolder.placeholder")}
            onSearch={(v) => {
              const name = v.trim().replace(/[\/]+/g, " ");
              if (name) onPick((shown === "/" ? "" : shown) + "/" + name);
            }}
          />
        </div>
      )}
      </>}
    </Modal>
  );
}

/** Is `a` the same folder as `b` or inside it (Dropbox paths ignore case)? */
export function isUnder(a: string, b: string): boolean {
  const n = (p: string) => "/" + p.trim().toLowerCase().replace(/^\/+|\/+$/g, "");
  const x = n(a);
  const y = n(b);
  return y === "/" || x === y || x.startsWith(y + "/");
}
