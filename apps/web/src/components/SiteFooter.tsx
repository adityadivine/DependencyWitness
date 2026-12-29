export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="footer-left">
        <span>DependencyWitness · MIT License</span>
        <span className="footer-sep" aria-hidden="true">·</span>
        <span>Declared compatibility does not prove runtime compatibility.</span>
      </div>
      <nav className="footer-contacts" aria-label="Developer contact">
        <a
          href="https://github.com/adityadivine/DependencyWitness"
          target="_blank"
          rel="noopener noreferrer"
        >
          GitHub
        </a>
        <a
          href="https://www.linkedin.com/in/adityadivine/"
          target="_blank"
          rel="noopener noreferrer"
        >
          LinkedIn
        </a>
        <a
          href="https://mail.google.com/mail/?view=cm&to=aditya.swe.work@gmail.com"
          target="_blank"
          rel="noopener noreferrer"
        >
          aditya.swe.work@gmail.com
        </a>
      </nav>
    </footer>
  );
}
