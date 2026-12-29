import { useState } from 'react';
import { SiteFooter } from './SiteFooter';
import { SiteHeader } from './SiteHeader';

const CONTACT_EMAIL = 'aditya.swe.work@gmail.com';
const LINKEDIN_URL = 'https://www.linkedin.com/in/adityadivine/';
const GITHUB_PROFILE_URL = 'https://github.com/adityadivine';

export function buildGmailComposeUrl(subject: string, body: string): string {
  const params = new URLSearchParams({
    view: 'cm',
    to: CONTACT_EMAIL,
    su: subject,
    body,
  });
  return `https://mail.google.com/mail/?${params.toString()}`;
}

export function buildMailtoUrl(subject: string, body: string): string {
  const params = new URLSearchParams({
    subject,
    body,
  });
  return `mailto:${CONTACT_EMAIL}?${params.toString()}`;
}

export function ContactPage() {
  const [name, setName] = useState('');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [status, setStatus] = useState('');

  function composeBody(): string {
    const trimmedName = name.trim();
    const header = trimmedName ? `From: ${trimmedName}\n\n` : '';
    return `${header}${message.trim()}`;
  }

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    const finalSubject =
      subject.trim() || 'DependencyWitness inquiry';
    const url = buildGmailComposeUrl(finalSubject, composeBody());
    window.open(url, '_blank', 'noopener,noreferrer');
    setStatus('Opened Gmail compose in a new tab.');
  }

  function openDefaultMail() {
    const finalSubject =
      subject.trim() || 'DependencyWitness inquiry';
    const url = buildMailtoUrl(finalSubject, composeBody());
    window.location.href = url;
    setStatus('Opened your default mail application (Apple Mail / system).');
  }

  return (
    <>
      <SiteHeader active="contact" />
      <main className="shell">
        <div className="intro">
          <h1>Contact us</h1>
          <p>
            Questions, bug reports, or collaboration ideas about
            DependencyWitness? Reach out directly using the details or email
            form below.
          </p>
        </div>

        <section className="panel" aria-label="Developer contact details">
          <h2 style={{ marginTop: 0 }}>Developer details</h2>
          <ul>
            <li>
              <strong>Email:</strong>{' '}
              <a
                href={`https://mail.google.com/mail/?view=cm&to=${CONTACT_EMAIL}`}
                target="_blank"
                rel="noopener noreferrer"
              >
                {CONTACT_EMAIL}
              </a>
            </li>
            <li>
              <strong>LinkedIn:</strong>{' '}
              <a
                href={LINKEDIN_URL}
                target="_blank"
                rel="noopener noreferrer"
              >
                linkedin.com/in/adityadivine
              </a>
            </li>
            <li>
              <strong>GitHub profile:</strong>{' '}
              <a
                href={GITHUB_PROFILE_URL}
                target="_blank"
                rel="noopener noreferrer"
              >
                github.com/adityadivine
              </a>
            </li>
          </ul>
        </section>

        <section className="panel" aria-label="Send an email">
          <h2 style={{ marginTop: 0 }}>Send an email</h2>
          <p className="source">
            Submitting opens Gmail compose or your device&apos;s default mail
            app (such as Apple Mail) with your message pre-filled. Nothing is
            sent to a server.
          </p>
          <form onSubmit={handleSubmit}>
            <div className="controls-row">
              <label>
                Your name (optional)
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Jane Doe"
                />
              </label>
              <label>
                Subject
                <input
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  placeholder="DependencyWitness feedback"
                  required
                />
              </label>
            </div>
            <label htmlFor="contact-message">Message</label>
            <textarea
              id="contact-message"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Write your message here..."
              rows={5}
              required
              style={{ width: '100%', marginTop: 6, marginBottom: 12 }}
            />
            <div className="controls-row">
              <button type="submit">Send via Gmail</button>
              <button
                type="button"
                className="btn-secondary"
                onClick={openDefaultMail}
              >
                Open Mail app (Apple / default)
              </button>
            </div>
          </form>
          <p role="status">{status}</p>
        </section>

        <SiteFooter />
      </main>
    </>
  );
}
