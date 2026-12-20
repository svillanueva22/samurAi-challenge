const { useState, useId } = React;
const cx = (...a) => a.filter(Boolean).join(' ');
/* Íconos: geometría de Lucide 0.460 (ISC), la familia que usa la landing. */
const PATHS = {"trending-up": "<polyline points=\"22 7 13.5 15.5 8.5 10.5 2 17\" /> <polyline points=\"16 7 22 7 22 13\" />", "tag": "<path d=\"M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z\" /> <circle cx=\"7.5\" cy=\"7.5\" r=\".5\" fill=\"currentColor\" />", "eye": "<path d=\"M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0\" /> <circle cx=\"12\" cy=\"12\" r=\"3\" />", "megaphone": "<path d=\"m3 11 18-5v12L3 14v-3z\" /> <path d=\"M11.6 16.8a3 3 0 1 1-5.8-1.6\" />", "layout-grid": "<rect width=\"7\" height=\"7\" x=\"3\" y=\"3\" rx=\"1\" /> <rect width=\"7\" height=\"7\" x=\"14\" y=\"3\" rx=\"1\" /> <rect width=\"7\" height=\"7\" x=\"14\" y=\"14\" rx=\"1\" /> <rect width=\"7\" height=\"7\" x=\"3\" y=\"14\" rx=\"1\" />", "message-circle-question": "<path d=\"M7.9 20A9 9 0 1 0 4 16.1L2 22Z\" /> <path d=\"M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3\" /> <path d=\"M12 17h.01\" />", "inbox": "<polyline points=\"22 12 16 12 14 15 10 15 8 12 2 12\" /> <path d=\"M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z\" />", "layout-dashboard": "<rect width=\"7\" height=\"9\" x=\"3\" y=\"3\" rx=\"1\" /> <rect width=\"7\" height=\"5\" x=\"14\" y=\"3\" rx=\"1\" /> <rect width=\"7\" height=\"9\" x=\"14\" y=\"12\" rx=\"1\" /> <rect width=\"7\" height=\"5\" x=\"3\" y=\"16\" rx=\"1\" />", "chart-column": "<path d=\"M3 3v16a2 2 0 0 0 2 2h16\" /> <path d=\"M18 17V9\" /> <path d=\"M13 17V5\" /> <path d=\"M8 17v-3\" />", "clock": "<circle cx=\"12\" cy=\"12\" r=\"10\" /> <polyline points=\"12 6 12 12 16 14\" />", "zap": "<path d=\"M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z\" />", "message-circle": "<path d=\"M7.9 20A9 9 0 1 0 4 16.1L2 22Z\" />", "instagram": "<rect width=\"20\" height=\"20\" x=\"2\" y=\"2\" rx=\"5\" ry=\"5\" /> <path d=\"M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z\" /> <line x1=\"17.5\" x2=\"17.51\" y1=\"6.5\" y2=\"6.5\" />", "box": "<path d=\"M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z\" /> <path d=\"m3.3 7 8.7 5 8.7-5\" /> <path d=\"M12 22V12\" />", "warehouse": "<path d=\"M22 8.35V20a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8.35A2 2 0 0 1 3.26 6.5l8-3.2a2 2 0 0 1 1.48 0l8 3.2A2 2 0 0 1 22 8.35Z\" /> <path d=\"M6 18h12\" /> <path d=\"M6 14h12\" /> <rect width=\"12\" height=\"12\" x=\"6\" y=\"10\" />", "truck": "<path d=\"M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2\" /> <path d=\"M15 18H9\" /> <path d=\"M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14\" /> <circle cx=\"17\" cy=\"18\" r=\"2\" /> <circle cx=\"7\" cy=\"18\" r=\"2\" />", "send": "<path d=\"M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z\" /> <path d=\"m21.854 2.147-10.94 10.939\" />", "search": "<circle cx=\"11\" cy=\"11\" r=\"8\" /> <path d=\"m21 21-4.3-4.3\" />", "users": "<path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2\" /> <circle cx=\"9\" cy=\"7\" r=\"4\" /> <path d=\"M22 21v-2a4 4 0 0 0-3-3.87\" /> <path d=\"M16 3.13a4 4 0 0 1 0 7.75\" />", "check": "<path d=\"M20 6 9 17l-5-5\" />", "x": "<path d=\"M18 6 6 18\" /> <path d=\"m6 6 12 12\" />", "plus": "<path d=\"M5 12h14\" /> <path d=\"M12 5v14\" />", "chevron-left": "<path d=\"m15 18-6-6 6-6\" />", "chevron-right": "<path d=\"m9 18 6-6-6-6\" />", "chevron-down": "<path d=\"m6 9 6 6 6-6\" />", "arrow-right": "<path d=\"M5 12h14\" /> <path d=\"m12 5 7 7-7 7\" />", "play": "<polygon points=\"6 3 20 12 6 21 6 3\" />"};
export function Icon({ name, size = 16, ...p }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill={name === 'play' ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p} dangerouslySetInnerHTML={{ __html: PATHS[name] || '' }} />;
}
export function Button({ variant = 'primary', size = 'md', href, icon, block, className, children, ...p }) {
  const c = cx('sa-btn', `sa-btn--${variant}`, `sa-btn--${size}`, block && 'sa-btn--block', className);
  const inner = <>{icon && <Icon name={icon} />}{children}</>;
  return href ? <a href={href} className={c} {...p}>{inner}</a> : <button type="button" className={c} {...p}>{inner}</button>;
}
export function IconButton({ icon, label, shape = 'circle', tone = 'ghost', size = 46, className, ...p }) {
  return <button type="button" aria-label={label} className={cx('sa-iconbtn', `sa-iconbtn--${shape}`, `sa-iconbtn--${tone}`, className)} style={{ width: size, height: size }} {...p}><Icon name={icon} size={18} /></button>;
}
export function Pill({ variant = 'glass', icon, children, className }) {
  return <span className={cx('sa-pill', `sa-pill--${variant}`, className)}>{icon && <Icon name={icon} size={18} />}<span>{children}</span></span>;
}
export function StatusPill({ tone = 'neutral', children }) { return <span className={cx('sa-status', `sa-status--${tone}`)}>{children}</span>; }
export function Tabs({ items, value, defaultValue, onChange, label = 'Herramientas' }) {
  const [own, setOwn] = useState(defaultValue ?? items[0].id); const cur = value ?? own;
  const pick = id => { setOwn(id); onChange && onChange(id); };
  const key = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!d) return; e.preventDefault(); const i = (items.findIndex(t => t.id === cur) + d + items.length) % items.length; pick(items[i].id); e.currentTarget.children[i].focus(); };
  return <div role="tablist" aria-label={label} className="sa-tabs" onKeyDown={key}>{items.map(t => <button type="button" role="tab" key={t.id} aria-selected={t.id === cur} tabIndex={t.id === cur ? 0 : -1} className="sa-tab" onClick={() => pick(t.id)}>{t.icon && <Icon name={t.icon} />}{t.label}</button>)}</div>;
}
export function ComparePanel({ tool, title, rows, beforeLabel = 'Lo que te pasa hoy', afterLabel = 'Con SamurAI', result, linkLabel, href = '#' }) {
  return <section className="sa-window"><header className="sa-window__bar"><i /><i /><i /><b>{tool}</b></header><div className="sa-window__body">
    <h3 className="sa-window__title">{title}</h3>
    <div className="sa-cmp"><div className="sa-cmp__head"><span className="sa-eyebrow sa-eyebrow--bad">{beforeLabel}</span><span className="sa-eyebrow sa-eyebrow--good">{afterLabel}</span></div>
      {rows.map((r, i) => <div className="sa-cmp__row" key={i}><p><span className="sa-mark sa-mark--bad"><Icon name="x" size={12} /></span>{r.before}</p><p className="is-after"><span className="sa-mark sa-mark--good"><Icon name="check" size={12} /></span>{r.after}</p></div>)}</div>
    {result && <div className="sa-cmp__result"><small><b>Resultado de un cliente</b> · {result.client}</small><p>{result.text}</p></div>}
    {linkLabel && <a className="sa-window__link" href={href}>{linkLabel}<Icon name="arrow-right" size={14} /></a>}
  </div></section>;
}
export function ResultCard({ area, client, children }) { return <article className="sa-result"><small><b>{area}</b> · {client}</small><p>{children}</p></article>; }
export function StatRow({ items }) { return <dl className="sa-stats">{items.map(s => <div key={s.label}><dt>{s.label}</dt><dd>{s.value}</dd></div>)}</dl>; }
export function ReplacedTools({ client, intro, tools, date }) {
  return <div className="sa-replaced"><p><b>{client}</b> {intro}</p><ul>{tools.map(t => <li key={t}><s>{t}</s></li>)}</ul>{date && <small>{date}</small>}</div>;
}
export function ExampleCard({ title, rows, tag = 'Ejemplo' }) {
  return <div className="sa-example"><header><b>{title}</b>{tag && <span className="sa-tag">{tag}</span>}</header>{rows.map((r, i) => <div className="sa-example__row" key={i}><span>{r.label}</span><StatusPill tone={r.tone}>{r.value}</StatusPill></div>)}</div>;
}
export function FeatureRow({ title, children, glow = 'indigo', reverse, media }) {
  return <section className={cx('sa-feature', reverse && 'sa-feature--reverse')}><div className="sa-feature__text"><h3>{title}</h3><p>{children}</p></div><div className={cx('sa-feature__media', `sa-glow--${glow}`)}>{media}</div></section>;
}
export function Testimonial({ quote, author, poster, onPlay }) {
  return <figure className="sa-testi"><div className="sa-testi__video" style={poster ? { backgroundImage: `url(${poster})` } : undefined}><IconButton icon="play" label={`Ver el testimonio de ${author}`} tone="solid" size={54} onClick={onPlay} /></div><blockquote>“{quote}”</blockquote><figcaption>{author}</figcaption></figure>;
}
export function ModuleCard({ module, tagline, included, onToggle, features, moreLabel, href = '#' }) {
  const id = module.toLowerCase();
  return <article className={cx('sa-module', `sa-module--${id}`, included && 'is-included')}><i className="sa-module__bar" /><header><h3><span>Samu</span> {module}</h3><button type="button" aria-pressed={!!included} aria-label={(included ? 'Sacar' : 'Sumar') + ' Samu ' + module} className="sa-module__toggle" onClick={onToggle}><Icon name={included ? 'check' : 'plus'} size={14} strokeWidth="3" /></button></header>
    <p className="sa-module__tag">{tagline}</p><Pill variant={included ? 'included' : 'dashed'}>{included ? 'Incluido en el plan' : 'Lo sumás si lo necesitás'}</Pill>
    <ul>{features.map(f => <li key={f.name}><span className="sa-module__icon"><Icon name={f.icon} size={15} /></span><div><b>{f.name}{f.extra && <em>{f.extra}</em>}</b><small>{f.text}</small></div></li>)}</ul>
    {moreLabel && <a href={href}>{moreLabel}</a>}</article>;
}
export function PlanBanner({ title, summary, modules, onRemove, perks, price, per = 'por mes', note, cta = 'Agendar una demo' }) {
  return <section className="sa-plan"><div><h3>{title}</h3><p>{summary}</p><div className="sa-plan__mods">{modules.map(m => <span key={m} className={`sa-plan__mod sa-module--${m.toLowerCase()}`}><i />Samu {m}<button type="button" aria-label={`Sacar Samu ${m}`} onClick={() => onRemove && onRemove(m)}><Icon name="x" size={12} /></button></span>)}</div><ul>{perks.map(p => <li key={p}><span><Icon name="check" size={12} strokeWidth="3" /></span>{p}</li>)}</ul></div><aside><p className="sa-plan__price"><span>Desde</span> <b>{price}</b> <span>{per}</span></p><p>{note}</p><Button block>{cta}</Button></aside></section>;
}
export function Callout({ badge, title, children }) { return <div className="sa-callout"><Pill variant="violet">{badge}</Pill><p><b>{title}</b> {children}</p></div>; }
export function Faq({ items, defaultOpen = -1 }) {
  const [open, set] = useState(defaultOpen); const id = useId();
  return <div className="sa-faq">{items.map((q, i) => <div key={q.q} className="sa-faq__item"><h3><button type="button" aria-expanded={open === i} aria-controls={id + i} onClick={() => set(open === i ? -1 : i)}>{q.q}<Icon name="plus" size={14} /></button></h3><div id={id + i} hidden={open !== i}><p>{q.a}</p></div></div>)}</div>;
}
export function AlertCard({ logoSrc, title, hint, amount }) { return <article className="sa-alert"><img src={logoSrc} alt="" /><div><b>{title}</b><small>{hint}</small></div><strong>{amount}</strong></article>; }
export function NavBar({ logoSrc, links, loginLabel = 'Ingresar', cta = 'Agendar una demo' }) {
  return <header className="sa-nav"><a href="#" className="sa-nav__logo"><img src={logoSrc} alt="SamurAI" /></a><nav>{links.map(l => <a key={l.label} href={l.href || '#'}>{l.label}{l.menu && <Icon name="chevron-down" size={14} />}</a>)}</nav><a className="sa-nav__login" href="#">{loginLabel}</a><Button variant="deep" size="sm">{cta}</Button></header>;
}
export function Footer({ logoSrc, tagline, badge, columns, legal, legalLinks }) {
  return <footer className="sa-footer"><div className="sa-footer__top"><div><img src={logoSrc} alt="SamurAI" /><p className="sa-footer__tag">{tagline}</p>{badge}</div>{columns.map(c => <div key={c.title}><h4>{c.title}</h4><ul>{c.links.map(l => <li key={l}><a href="#">{l}</a></li>)}</ul></div>)}</div><div className="sa-footer__legal"><span>{legal}</span><span>{legalLinks.map(l => <a key={l} href="#">{l}</a>)}</span></div></footer>;
}
export function AuraSection({ children, className }) { return <section className={cx('sa-aura', className)}><div className="sa-aura__in">{children}</div></section>; }
