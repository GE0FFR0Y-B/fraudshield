import { DragEvent, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { fmtDate, fmtNum } from '../components/format';
import { ErrorBox, Loading, Pagination, errorText, useFetch } from '../components/ui';
import { useI18n } from '../i18n';
import { api, download } from '../services/api';

export function ImportPage() {
  const { t, locale } = useI18n();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const [preview, setPreview] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(1);
  const hist = useFetch<any>(() => api('/imports', { params: { page, page_size: 8 } }), [page, result]);

  const pick = (f: File | null) => { setFile(f); setPreview(null); setResult(null); setErr(null); };
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files?.[0] ?? null); };
  const send = async (path: string) => {
    if (!file) return null;
    const form = new FormData(); form.append('file', file);
    setBusy(true); setErr(null);
    try { return await api(path, { method: 'POST', form }); } catch (e) { setErr(errorText(t, e)); return null; } finally { setBusy(false); }
  };
  const doPreview = async () => { const r = await send('/imports/preview'); if (r) setPreview(r); };
  const doImport = async () => { const r = await send('/imports'); if (r) { setResult(r); setPreview(null); } };
  const errList = (errs: any[]) => (
    <div className="table-wrap"><table>
      <thead><tr><th>{t('imp.row')}</th><th>{t('imp.field')}</th><th>{t('imp.error')}</th><th>{t('imp.value')}</th></tr></thead>
      <tbody>{errs.map((e, i) => <tr key={i}><td>{e.row}</td><td className="mono">{e.field}</td><td>{t(`imperr.${e.code}`)}</td><td className="mono">{e.value}</td></tr>)}</tbody>
    </table></div>
  );
  return (
    <>
      <div className="page-head"><div><h1>{t('imp.title')}</h1><p className="muted">{t('imp.subtitle')}</p></div></div>
      <section className="card">
        <div className={`drop ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
          <p><strong>{file ? file.name : t('imp.drop')}</strong>{file && <span className="muted"> ({fmtNum(file.size / 1024, locale, 1)} Ko)</span>}</p>
          <input ref={input} type="file" accept=".csv,text/csv" hidden onChange={(e) => pick(e.target.files?.[0] ?? null)} aria-label={t('imp.choose')} />
          <div className="row-actions" style={{ justifyContent: 'center' }}>
            <button className="btn" onClick={() => input.current?.click()}>{t('imp.choose')}</button>
            <button className="btn" disabled={!file || busy} onClick={doPreview}>{t('imp.preview')}</button>
            <button className="btn primary" disabled={!file || busy} onClick={doImport}>{busy ? t('common.loading') : t('imp.confirm')}</button>
          </div>
          <small className="muted">{t('imp.format_hint')}</small>
        </div>
        {err && <div className="banner err" role="alert" style={{ marginTop: '1rem' }}>{err}</div>}
      </section>

      {preview && (
        <section className="card">
          <h2>{t('imp.preview_title')}</h2>
          <p>{t('imp.preview_sum', { total: preview.total_rows, valid: preview.valid_rows, rejected: preview.rejected_rows })}</p>
          <div className="table-wrap"><table>
            <thead><tr>{preview.headers.map((h: string) => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>{preview.preview.map((r: any, i: number) => <tr key={i}>{preview.headers.map((h: string) => <td key={h} className="mono">{r[h]}</td>)}</tr>)}</tbody>
          </table></div>
          {preview.errors.length > 0 && <><h3 style={{ marginTop: '1rem' }}>{t('imp.errors')}</h3>{errList(preview.errors)}</>}
        </section>
      )}
      {result && (
        <section className="card">
          <h2>{t('imp.result')}</h2>
          <div className={`banner ${result.rejected_rows ? '' : 'ok'}`} role="status">
            {t('imp.result_sum', { accepted: result.accepted_rows, rejected: result.rejected_rows, scored: result.scored_rows, alerts: result.alerts_created })}
            {result.status === 'processing' && <> {t('imp.processing')}</>}
          </div>
          {result.rejected_rows > 0 && <div className="row-actions" style={{ marginBottom: '.75rem' }}><button className="btn" onClick={() => download(`/imports/${result.id}/errors.csv`, {}, `import_${result.id}_errors.csv`)}>{t('imp.download_errors')}</button></div>}
          {result.errors?.length > 0 && errList(result.errors.slice(0, 50))}
          {result.alerts_created > 0 && <p><Link className="btn primary" to="/alerts">{t('imp.see_alerts')}</Link></p>}
        </section>
      )}
      <section className="card">
        <h2>{t('imp.history')}</h2>
        {hist.loading && !hist.data ? <Loading /> : hist.error ? <ErrorBox error={hist.error} onRetry={hist.reload} /> : (
          <>
            <div className="table-wrap"><table>
              <thead><tr><th>#</th><th>{t('imp.file')}</th><th>{t('tx.date')}</th><th>{t('imp.by')}</th><th className="num">{t('imp.accepted')}</th><th className="num">{t('imp.rejected')}</th><th className="num">{t('imp.alerts')}</th><th>{t('tx.status')}</th></tr></thead>
              <tbody>{hist.data.items.map((b: any) => (
                <tr key={b.id}><td>{b.id}</td><td>{b.filename}</td><td>{fmtDate(b.created_at, locale)}</td><td>{b.imported_by?.name ?? '—'}</td><td className="num">{b.accepted_rows}</td><td className="num">{b.rejected_rows}</td><td className="num">{b.alerts_created}</td><td>{t(`impstatus.${b.status}`)}</td></tr>))}
              </tbody>
            </table></div>
            <Pagination page={hist.data.page} pages={hist.data.pages} total={hist.data.total} onPage={setPage} />
          </>
        )}
      </section>
    </>
  );
}
