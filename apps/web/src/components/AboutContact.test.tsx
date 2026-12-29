import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from 'vitest';
import { AboutPage } from './AboutPage';
import {
  ContactPage,
  buildGmailComposeUrl,
  buildMailtoUrl,
} from './ContactPage';

test('AboutPage renders mission, MIT license, and Contact link', () => {
  const html = renderToStaticMarkup(createElement(AboutPage));
  expect(html).toContain('About DependencyWitness');
  expect(html).toContain('MIT License');
  expect(html).toContain('href="#/contact"');
  expect(html).toContain('aria-current="page"');
});

test('ContactPage renders developer details and Gmail/Mail app form', () => {
  const html = renderToStaticMarkup(createElement(ContactPage));
  expect(html).toContain('aditya.swe.work@gmail.com');
  expect(html).toContain('https://www.linkedin.com/in/adityadivine/');
  expect(html).toContain('https://github.com/adityadivine');
  expect(html).toContain('Send via Gmail');
  expect(html).toContain('Open Mail app (Apple / default)');
  expect(html).toContain('role="status"');
});

test('Contact compose helpers build Gmail and mailto URLs', () => {
  const gmail = buildGmailComposeUrl('Hello', 'Testing body');
  expect(gmail).toContain('https://mail.google.com/mail/?');
  expect(gmail).toContain('to=aditya.swe.work%40gmail.com');
  expect(gmail).toContain('su=Hello');
  expect(gmail).toContain('body=Testing+body');

  const mailto = buildMailtoUrl('Hello', 'Testing body');
  expect(mailto).toContain('mailto:aditya.swe.work@gmail.com?');
  expect(mailto).toContain('subject=Hello');
  expect(mailto).toContain('body=Testing+body');
});
