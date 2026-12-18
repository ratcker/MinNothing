import React, { useEffect, useReducer, useState } from "react";
import { readRegistry } from "../api.js";
import { Icon, Modal } from "./ui";

const formatter = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });
const formatDate = value => formatter.format(new Date(value));
const reference = id => "НИ-" + String(id).padStart(6, "0");

export function useRegistry() {
  const [history, setHistory] = useState({});
  const [stats, setStats] = useState({});
  const [loading, setLoading] = useState(true);
  const [revision, refresh] = useReducer(value => value + 1, 0);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    let current = true;

    // Keep each last successful result if only one endpoint is down.
    async function load(path, update) {
      try {
        const data = await readRegistry(path, controller.signal);
        if (current) update({ data, updated: new Date() });
      } catch {
        if (current) update(previous => ({ ...previous, error: true }));
      }
    }

    setLoading(true);
    Promise.all([load("applications", setHistory), load("stats", setStats)]).then(() => {
      clearTimeout(timeout);
      if (current) setLoading(false);
    });
    return () => {
      current = false;
      controller.abort();
    };
  }, [revision]);

  return { history, stats, loading, refresh };
}

export function Receipt({ application, onClose }) {
  const approved = application.status === "approved";
  return (
    <Modal title={approved ? "Заявление исполнено" : "Заявление подано"}
      icon={approved ? "check" : "clock"} onClose={onClose}>
      <p>{approved ? "Ничего предоставлено в полном объёме. Дополнительных действий не требуется." :
        "Проверьте статус в разделе «Последние заявления»."}</p>
      <dl className="receipt">
        <div><dt>Услуга</dt><dd>Получение ничего</dd></div>
        <div><dt>Номер заявления</dt><dd>{reference(application.id)}</dd></div>
        <div><dt>Дата подачи</dt><dd>{formatDate(application.created_at)}</dd></div>
      </dl>
    </Modal>
  );
}

const counts = new Intl.PluralRules("ru-RU");
const forms = { one: "заявление", few: "заявления", many: "заявлений" };

function ApplicationRow({ application, onOpen }) {
  const { id, created_at, status } = application;
  const approved = status === "approved";
  return (
    <li>
      <button className="record" onClick={() => onOpen(application)} aria-haspopup="dialog">
        <span className="reference"><Icon name="file" size={21}/>{reference(id)}</span>
        <time dateTime={created_at}>{formatDate(created_at)}</time>
        <span className={approved ? "status success" : "status"}>
          <Icon name={approved ? "check" : "clock"} size={16}/>
          {approved ? "Исполнено" : "Подано"}
        </span>
        <Icon name="right" size={18}/>
      </button>
    </li>
  );
}

function History({ history, refresh, loading, onOpen }) {
  const { data, error } = history;
  return (
    <section className="panel history" id="applications" tabIndex={-1} aria-labelledby="history-title">
      <div className="panel-heading">
        <h2 id="history-title">Последние заявления</h2>
        <button className="link refresh" onClick={loading ? undefined : refresh}
          aria-disabled={loading} aria-label="Обновить сведения">
          <Icon name="refresh" size={19}/><span>{loading ? "Обновляем…" : "Обновить"}</span>
        </button>
      </div>
      <div role="status">
        {error && !loading && (
          <div className="notice">
            <Icon name="warning"/>
            {data ? "Не удалось обновить реестр. Показаны предыдущие сведения." :
              "Не удалось загрузить заявления. Попробуйте обновить список позже."}
          </div>
        )}
        {!error && <span className="sr-only">{loading ? "Обновляем сведения…" : "Реестр обновлён"}</span>}
      </div>
      {!data && loading && <div className="skeleton rows" aria-hidden="true"/>}
      {data?.length === 0 && (
        <div className="empty">
          <span className="symbol"><Icon name="tray" size={29}/></span>
          <h3>Заявлений пока нет</h3>
          <p>Здесь появятся последние заявления всех пользователей.</p>
          <a className="link" href="#service">Перейти к услуге<Icon name="arrow" size={18}/></a>
        </div>
      )}
      {data?.length > 0 && (
        <>
          <div className="columns" aria-hidden="true">
            <span>Номер заявления</span><span>Дата подачи</span><span>Статус</span>
          </div>
          <ul aria-label="Общий реестр">
            {data.map(application => (
              <ApplicationRow key={application.id} application={application} onOpen={onOpen}/>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function Statistics({ stats, refresh, loading }) {
  return (
    <section className="panel stats" aria-labelledby="stats-title">
      <h2 id="stats-title">Статистика услуги</h2>
      <div role="status">
        {stats.data && (
          <>
            <strong>{stats.data.total.toLocaleString("ru-RU")}</strong>
            <p>{forms[counts.select(stats.data.total)]} за всё время</p>
          </>
        )}
        {loading && !stats.data && <div className="skeleton counter"/>}
        {stats.error && !loading ? (
          <div className="stats-error">
            {stats.data ? "Данные могут быть устаревшими" : "Статистика недоступна"}
            <button className="link" onClick={refresh}>Повторить запрос</button>
          </div>
        ) : stats.updated && (
          <div className="updated">Обновлено в {stats.updated.toLocaleTimeString("ru-RU", {
            hour: "2-digit", minute: "2-digit",
          })}</div>
        )}
      </div>
    </section>
  );
}

const questions = [
  ["Кто может получить ничего?", "Любое физическое лицо. Регистрация, паспорт и подтверждение отсутствия чего-либо не нужны."],
  ["Что я получу в результате?", "Ничего в полном объёме. После подачи вы увидите номер заявления и решение министерства."],
  ["Как проверить статус?", "Откройте «Последние заявления» и выберите нужный номер. В общем реестре видны десять последних заявлений всех пользователей."],
  ["Можно ли подать повторно?", "Да, количество обращений не ограничено. Ранее полученное ничего возвращать не нужно."],
];

function FAQ() {
  return (
    <section className="panel faq" id="help" tabIndex={-1} aria-labelledby="faq-title">
      <h2 id="faq-title">Частые вопросы</h2>
      {questions.map(([question, answer]) => (
        <details key={question}>
          <summary>{question}<Icon name="down" size={19}/></summary>
          <p>{answer}</p>
        </details>
      ))}
    </section>
  );
}

export default function Registry({ history, stats, loading, refresh, onOpen }) {
  return (
    <div className="container registry">
      <History history={history} loading={loading} refresh={refresh} onOpen={onOpen}/>
      <div className="sidebar">
        <Statistics stats={stats} loading={loading} refresh={refresh}/>
        <FAQ/>
      </div>
    </div>
  );
}
