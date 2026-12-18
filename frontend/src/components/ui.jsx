import React, { useLayoutEffect, useRef } from "react";

const circle = <circle cx="12" cy="12" r="9.5"/>;
const paths = {
  help: <>{circle}<path d="M9 9a3 3 0 1 1 4.5 2.6C12.2 12.3 12 13 12 14m0 3h.01"/></>,
  menu: <path d="M3 5h18M3 12h18M3 19h18"/>,
  close: <path d="m5 5 14 14M19 5 5 19"/>,
  right: <path d="m9 6 6 6-6 6"/>,
  arrow: <path d="M3 12h17m-7-7 7 7-7 7"/>,
  down: <path d="m6 9 6 6 6-6"/>,
  external: <path d="M6 18 18 6M6 6h12v12"/>,
  clock: <>{circle}<path d="M12 6.5V12l4 2.5"/></>,
  ruble: <>{circle}<path d="M10 17V7h3.5a3 3 0 0 1 0 6H8.2m0 2.3H14"/></>,
  file: <path d="M14 2.5H6A1.5 1.5 0 0 0 4.5 4v16A1.5 1.5 0 0 0 6 21.5h12a1.5 1.5 0 0 0 1.5-1.5V8L14 2.5ZM14 3v5h5M8.5 12h7m-7 4h5"/>,
  refresh: <path d="M3.3 10a9 9 0 0 1 15-4.3L21 8.5M21 3v5.5h-5.5M20.7 14a9 9 0 0 1-15 4.3L3 15.5M3 21v-5.5h5.5"/>,
  check: <>{circle}<path d="m7.7 12.2 2.8 2.8 5.9-6"/></>,
  warning: <>{circle}<path d="M12 7v6m0 3.5h.01"/></>,
  tray: <path d="M3 13h5l2 3h4l2-3h5m-18 0 3.5-8h11l3.5 8v6H3z"/>,
};

export function Icon({ name, size = 22 }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {paths[name]}
    </svg>
  );
}

export function Modal({ title, icon, children, onClose }) {
  const dialog = useRef(null);
  // Close while the element is still mounted so the browser restores focus.
  useLayoutEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);

  return (
    <dialog ref={dialog} aria-labelledby="modal-title" onCancel={onClose}
      onClick={event => { if (event.target === dialog.current) onClose(); }}>
      <div className="dialog-content">
        <button aria-label="Закрыть" className="close" onClick={onClose}><Icon name="close"/></button>
        {icon && <span className={icon === "check" ? "symbol success" : "symbol"}><Icon name={icon} size={30}/></span>}
        <h2 id="modal-title">{title}</h2>
        {children}
        <button className="primary" onClick={onClose}>Понятно</button>
      </div>
    </dialog>
  );
}
