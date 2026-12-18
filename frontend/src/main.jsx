import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/golos-text";
import { submissionMessage, submitApplication } from "./api.js";
import { Icon, Modal } from "./components/ui";
import Registry, { Receipt, useRegistry } from "./components/Registry";
import mark from "./assets/mark.svg";
import "./styles.css";

function Header({ onAbout }) {
  const [expanded, setExpanded] = useState(false);
  const [hash, setHash] = useState(location.hash);
  const toggle = useRef(null);

  useEffect(() => {
    const onHashChange = () => setHash(location.hash);
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const section = ["#applications", "#help"].includes(hash) ? hash : "#top";
  const current = href => section === href ? "location" : undefined;

  function closeMenu() {
    if (expanded) toggle.current.focus();
    setExpanded(false);
  }

  return (
    <header id="top" onKeyDown={event => {
      if (event.key === "Escape") closeMenu();
    }} onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setExpanded(false);
    }}>
      <div className="container header-inner">
        <a className="brand" href="#top" onClick={() => setExpanded(false)}>
          <img src={mark} width="36" height="36" alt=""/>
          Министерство ничего
        </a>
        <button className="menu-toggle" ref={toggle} aria-controls="navigation"
          aria-label={expanded ? "Закрыть меню" : "Открыть меню"} aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}>
          <Icon name={expanded ? "close" : "menu"} size={25}/>
        </button>
        <nav id="navigation" aria-label="Основная навигация" className={expanded ? "expanded" : ""}>
          <a href="#top" aria-current={current("#top")} onClick={closeMenu}>Главная</a>
          <a href="#applications" aria-current={current("#applications")} onClick={closeMenu}>Заявления</a>
          <button onClick={() => { closeMenu(); onAbout(); }} aria-haspopup="dialog">О министерстве</button>
          <a className="help" href="#help" aria-current={current("#help")} onClick={closeMenu}>
            <Icon name="help" size={20}/>Помощь
          </a>
        </nav>
      </div>
    </header>
  );
}

const facts = [
  ["clock", "Срок оказания", "Мгновенно"],
  ["ruble", "Госпошлина", "Бесплатно"],
  ["file", "Документы", "Не требуются"],
];

function Service({ onDetails, onSuccess }) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      onSuccess(await submitApplication());
    } catch (requestError) {
      setError(submissionMessage(requestError));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="service" id="service" aria-labelledby="title" tabIndex={-1}>
      <div className="hero">
        <div className="container intro">
          <h1 id="title">Получение ничего</h1>
          <p>Государственная услуга по предоставлению ничего физическим лицам в электронном виде</p>
          <form onSubmit={submit} aria-busy={submitting}>
            <button type="submit" className="primary" aria-disabled={submitting} aria-haspopup="dialog">
              {submitting ? "Отправляем…" : "Подать заявление"}
            </button>
            <button type="button" className="link" onClick={onDetails} aria-haspopup="dialog">
              Об услуге<Icon name="arrow" size={20}/>
            </button>
          </form>
        </div>
      </div>
      {error && <div role="alert" className="container notice"><Icon name="warning"/>
        <div>{error} <a href="#applications">К заявлениям</a></div>
      </div>}
      <dl className="container panel facts">
        {facts.map(([icon, label, value]) => (
          <div key={icon}>
            <dt><span className="symbol"><Icon name={icon} size={26}/></span>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Details({ view, onClose }) {
  if (view === "about") {
    return (
      <Modal title="О министерстве" onClose={onClose}>
        <img className="seal" src={mark} width="53" height="53" alt=""/>
        <p>Министерство ничего отвечает за своевременное предоставление ничего каждому обратившемуся.</p>
        <p>Ведомство работает на платформе ОпенПейч. Приём заявлений ведётся круглосуточно, в том числе в дни, когда ничего не происходит.</p>
        <p>Это сатирический проект. Он не связан с государственными органами и не оказывает реальных государственных услуг.</p>
      </Modal>
    );
  }
  if (view === "service") {
    return (
      <Modal title="Получение ничего" icon="file" onClose={onClose}>
        <h3>Как подать заявление</h3>
        <p>Нажмите «Подать заявление». Оно сразу поступит в министерство. Регистрация, документы и оплата не нужны.</p>
        <h3>Где посмотреть результат</h3>
        <p>Решение появится на экране. Номер, дата подачи и статус попадут в общий реестр десяти последних заявлений.</p>
        <h3>Срок действия</h3>
        <p>Ничего предоставляется бессрочно.</p>
      </Modal>
    );
  }
  return <Receipt application={view} onClose={onClose}/>;
}

function App() {
  const registry = useRegistry();
  const [view, setView] = useState(null);

  function showResult(result) {
    setView(result);
    registry.refresh();
  }

  return (
    <>
      <a className="skip" href="#service">Перейти к услуге</a>
      <Header onAbout={() => setView("about")}/>
      <main>
        <Service onDetails={() => setView("service")} onSuccess={showResult}/>
        <Registry {...registry} onOpen={setView}/>
      </main>
      <footer>
        <div className="container footer-inner">
          <div>
            <strong>© Министерство ничего, 2026</strong>
            <p>Сатирический проект, не связанный с государственными органами.</p>
          </div>
          <a className="link" href="https://опенпейч.рф" target="_blank" rel="noreferrer">
            Платформа ОпенПейч <Icon name="external" size={18}/>
          </a>
        </div>
      </footer>
      {view && <Details key={view.id ?? view} view={view} onClose={() => setView(null)}/>}
    </>
  );
}

createRoot(document.getElementById("root")).render(
  <React.StrictMode><App/></React.StrictMode>
);
