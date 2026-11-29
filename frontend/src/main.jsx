import React, { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";


const API = "/api";

function formatDate(value) {
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function App() {
  const [applications, setApplications] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [showSuccess, setShowSuccess] = useState(false);

  const loadData = useCallback(async () => {
    try {
      setError("");
      const [applicationsResponse, statsResponse] = await Promise.all([
        fetch(`${API}/applications`),
        fetch(`${API}/stats`),
      ]);
      if (!applicationsResponse.ok || !statsResponse.ok) {
        throw new Error("Не удалось получить сведения");
      }
      const [applicationsData, statsData] = await Promise.all([
        applicationsResponse.json(),
        statsResponse.json(),
      ]);
      setApplications(applicationsData);
      setTotal(statsData.total);
    } catch (requestError) {
      setError(requestError.message || "Не удалось получить сведения");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!showSuccess) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") setShowSuccess(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [showSuccess]);

  const submitApplication = async () => {
    setSubmitting(true);
    setError("");
    try {
      const response = await fetch(`${API}/applications`, { method: "POST" });
      if (!response.ok) throw new Error("Не удалось подать заявление");
      await loadData();
      setShowSuccess(true);
    } catch (requestError) {
      setError(requestError.message || "При обработке запроса произошла ошибка");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page-shell">
      <div className="government-bar">
        <div className="container government-bar__inner">
          <a href="https://опенпейч.рф" target="_blank" rel="noreferrer">
            Правительство ОпенПейч
          </a>
          <span aria-hidden="true">|</span>
          <span>Федеральные органы исполнительной власти</span>
        </div>
      </div>

      <header className="site-header">
        <div className="container site-header__inner">
          <div className="brand-mark" aria-hidden="true"><span /></div>
          <div className="brand-copy">
            <div className="brand-name">госничего</div>
            <p>Федеральный орган исполнительной власти ОпенПейч</p>
          </div>
          <div className="ministry-title">
            <strong>Министерство ничего</strong>
            <span>Ничего лишнего. Только ничего.</span>
          </div>
        </div>
      </header>

      <main className="container main-content">
        <nav className="breadcrumbs" aria-label="Навигационная цепочка">
          <span>Главная</span><span aria-hidden="true">/</span><span>Услуги</span>
        </nav>

        <section className="service-card">
          <div className="service-intro">
            <span className="service-label">Федеральная услуга</span>
            <h1>Получение ничего</h1>
            <p className="service-description">
              Государственная услуга по предоставлению ничего физическим лицам в электронном виде.
            </p>

            <dl className="service-facts">
              <div><dt>Срок оказания</dt><dd>Мгновенно</dd></div>
              <div><dt>Государственная пошлина</dt><dd>0 ₽</dd></div>
              <div><dt>Результат</dt><dd>Ничего</dd></div>
            </dl>

            <button className="primary-button" onClick={submitApplication} disabled={submitting}>
              {submitting ? "Заявление направляется…" : "Подать заявление"}
            </button>
            <p className="action-note">Дополнительные документы и сведения не требуются.</p>
            {error && <div className="error-message" role="alert">{error}</div>}
          </div>

          <aside className="stat-panel" aria-label="Статистика услуги">
            <span>Успешно исполнено заявлений</span>
            <strong>{loading ? "—" : total.toLocaleString("ru-RU")}</strong>
            <p>Сведения обновляются в режиме реального времени</p>
          </aside>
        </section>

        <section className="history-section">
          <div className="section-heading">
            <div>
              <span className="eyebrow">Открытые сведения</span>
              <h2>Последние заявления</h2>
            </div>
            <button className="text-button" onClick={loadData} disabled={loading}>Обновить сведения</button>
          </div>

          <div className="history-card">
            {loading ? (
              <div className="empty-state">Загрузка сведений…</div>
            ) : applications.length === 0 ? (
              <div className="empty-state">Исполненные заявления пока отсутствуют.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Номер заявления</th><th>Дата подачи</th><th>Статус</th></tr></thead>
                  <tbody>
                    {applications.map((application) => (
                      <tr key={application.id}>
                        <td>НИ-{String(application.id).padStart(6, "0")}</td>
                        <td>{formatDate(application.created_at)}</td>
                        <td><span className="status-badge">Исполнено</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </main>

      <footer className="site-footer">
        <div className="container footer-grid">
          <div>
            <div className="footer-brand">Министерство ничего, 2026.</div>
            <p>Подведомственно Правительству ОпенПейч.</p>
          </div>
          <div>
            <p>Информационная система функционирует на облачной платформе OpenPage.</p>
            <p>Все права на ничего защищены.</p>
          </div>
        </div>
        <div className="container disclaimer">
          Пародийный проект, не связанный с реальными государственными органами.
        </div>
      </footer>

      {showSuccess && (
        <div className="modal-backdrop" role="presentation" onMouseDown={() => setShowSuccess(false)}>
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="success-title"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <div className="success-icon" aria-hidden="true">✓</div>
            <h2 id="success-title">Заявление исполнено</h2>
            <p>
              Ваше заявление успешно рассмотрено! Вам предоставлено ничего в полном объёме.
              Дополнительных действий не требуется.
            </p>
            <button className="primary-button" onClick={() => setShowSuccess(false)} autoFocus>Понятно</button>
          </section>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")).render(
  <React.StrictMode><App /></React.StrictMode>
);
