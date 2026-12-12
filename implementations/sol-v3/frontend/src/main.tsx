import { createRoot } from "react-dom/client";
import { FindRoom } from "./FindRoom";
import { Reservations } from "./Reservations";
import { Rooms } from "./Rooms";
import { en } from "./en";
import "./style.css";

document.title = en.pageTitle;

function App() {
  return (
    <>
      <header>
        <a className="brand" href="#">
          {en.brand}
          <span aria-hidden="true">✳</span>
        </a>
        <span className="timezone">{en.timezone}</span>
      </header>
      <main>
        <div className="hero">
          <p className="eyebrow">{en.eyebrow}</p>
          <h1>{en.heading}</h1>
          <p>{en.intro}</p>
          <div className="hours">
            <span aria-hidden="true">◷</span> {en.hours}
          </div>
        </div>
        <Rooms />
        <FindRoom />
        <Reservations />
      </main>
      <footer>
        <span>{en.brand}</span>
        <span>{en.footer}</span>
      </footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
