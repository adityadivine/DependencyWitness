import { ThemeToggle } from './ThemeToggle';

export function SiteHeader({
  active,
}: {
  active: 'explorer' | 'investigations' | 'ai' | 'docs' | 'about' | 'contact';
}) {
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <div className="site-header-main">
          <a
            href="#/"
            className="brand-link"
            aria-label="DependencyWitness home"
            onClick={() => {
              const reduced =
                window.matchMedia?.('(prefers-reduced-motion: reduce)')
                  .matches ?? false;
              window.scrollTo({
                top: 0,
                behavior: reduced ? 'auto' : 'smooth',
              });
            }}
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              className="brand-mark"
            >
              <rect x="3" y="3" width="7" height="7" rx="1.5" />
              <rect x="14" y="14" width="7" height="7" rx="1.5" />
              <path d="M10 6.5h4a2.5 2.5 0 0 1 2.5 2.5V14" />
            </svg>
            <span className="brand">DependencyWitness</span>
          </a>
          <nav className="site-nav" aria-label="Primary navigation">
            <a
              href="#/"
              className={active === 'explorer' ? 'nav-link active' : 'nav-link'}
              aria-current={active === 'explorer' ? 'page' : undefined}
            >
              Package explorer
            </a>
            <a
              href="#/investigations"
              className={
                active === 'investigations' ? 'nav-link active' : 'nav-link'
              }
              aria-current={active === 'investigations' ? 'page' : undefined}
            >
              Saved investigations
            </a>
            <a
              href="#/ai"
              className={active === 'ai' ? 'nav-link active' : 'nav-link'}
              aria-current={active === 'ai' ? 'page' : undefined}
            >
              AI assistant
            </a>
            <a
              href="#/docs"
              className={active === 'docs' ? 'nav-link active' : 'nav-link'}
              aria-current={active === 'docs' ? 'page' : undefined}
            >
              Docs
            </a>
            <a
              href="#/about"
              className={active === 'about' ? 'nav-link active' : 'nav-link'}
              aria-current={active === 'about' ? 'page' : undefined}
            >
              About
            </a>
            <a
              href="#/contact"
              className={active === 'contact' ? 'nav-link active' : 'nav-link'}
              aria-current={active === 'contact' ? 'page' : undefined}
            >
              Contact
            </a>
            <ThemeToggle />
          </nav>
        </div>
        <a
          href="https://github.com/adityadivine/DependencyWitness"
          target="_blank"
          rel="noopener noreferrer"
          className="header-github-mobile"
          aria-label="DependencyWitness repository on GitHub"
        >
          <img
            src={`${import.meta.env.BASE_URL}github-dark.gif`}
            alt=""
            className="hero-mark-dark"
            width={64}
            height={64}
          />
          <img
            src={`${import.meta.env.BASE_URL}github-light.gif`}
            alt=""
            className="hero-mark-light"
            width={64}
            height={64}
          />
        </a>
      </div>
    </header>
  );
}
