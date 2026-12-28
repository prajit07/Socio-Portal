import { useTranslation } from 'react-i18next';
import { MessageCircle, Check } from 'lucide-react';
import { WHATSAPP_DISPLAY, WHATSAPP_LINK, WHATSAPP_QR, WHATSAPP_NUMBER } from '../lib/whatsapp';

const POINTS = [
  'No account needed',
  'Works in 6 Indian languages',
  'Send photos, voice notes and location',
  'Status updates come to your WhatsApp',
];

function OpenButton({ size = 'lg' }) {
  const { t } = useTranslation();
  const pad = size === 'lg' ? 'px-6 py-3 text-base' : 'px-4 py-2 text-sm';
  return (
    <a
      href={WHATSAPP_LINK}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex items-center justify-center gap-2 rounded-full bg-[#1FA855] font-semibold text-white shadow-sm transition-colors hover:bg-[#178A45] ${pad}`}
    >
      <MessageCircle className="h-5 w-5" aria-hidden="true" />
      {t('Open WhatsApp')}
    </a>
  );
}

// compact: one line for pages that already have their own form.
export default function WhatsAppReport({ compact = false }) {
  const { t } = useTranslation();

  if (compact) {
    return (
      <div className="flex flex-col gap-3 rounded-card border border-[#1FA855]/30 bg-[#1FA855]/5 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="font-semibold text-primary-navy">{t('Prefer WhatsApp? Report from your phone without an account.')}</p>
          <p className="mt-0.5 text-sm text-ink-soft">
            {WHATSAPP_DISPLAY} · {t('WhatsApp reports are tracked in the WhatsApp chat.')}
          </p>
        </div>
        <OpenButton size="sm" />
      </div>
    );
  }

  return (
    <section id="whatsapp" className="bg-[#1FA855]/5 py-16">
      <div className="mx-auto grid max-w-[1280px] grid-cols-1 items-center gap-10 px-4 sm:px-6 lg:grid-cols-[1fr_auto] lg:px-8">
        <div>
          <h2 className="text-3xl font-extrabold text-primary-navy sm:text-4xl">{t('Report on WhatsApp')}</h2>
          <p className="mt-3 max-w-2xl text-ink-soft">
            {t('For local people: no app or account needed. Send Hi and report a problem in your own language.')}
          </p>
          <ul className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {POINTS.map((p) => (
              <li key={p} className="flex items-start gap-2 text-ink">
                <Check className="mt-0.5 h-5 w-5 shrink-0 text-[#1FA855]" aria-hidden="true" />
                {t(p)}
              </li>
            ))}
          </ul>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <OpenButton />
            <a href={`tel:+${WHATSAPP_NUMBER}`} className="text-lg font-bold text-primary-navy">{WHATSAPP_DISPLAY}</a>
          </div>
        </div>
        <figure className="mx-auto text-center">
          <img
            src={WHATSAPP_QR}
            alt={t('QR code to chat with Socio Connect on WhatsApp')}
            width="200"
            height="200"
            loading="lazy"
            className="rounded-card border border-line bg-white p-3"
          />
          <figcaption className="mt-2 text-sm text-ink-muted">{t('Scan with your phone camera')}</figcaption>
        </figure>
      </div>
    </section>
  );
}
