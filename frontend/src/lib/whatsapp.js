// Socio Connect WhatsApp bot. Local people can report a problem there
// without an account, in English, Hindi, Tamil, Telugu, Kannada or Malayalam.
// Override with VITE_WHATSAPP_NUMBER (digits with country code) if the number changes.
const digits = (import.meta.env.VITE_WHATSAPP_NUMBER || '919965645007').replace(/\D/g, '');

export const WHATSAPP_NUMBER = digits;

// "+91 99656 45007" for Indian numbers, "+<digits>" otherwise.
export const WHATSAPP_DISPLAY =
  digits.length === 12 && digits.startsWith('91')
    ? `+91 ${digits.slice(2, 7)} ${digits.slice(7)}`
    : `+${digits}`;

// Opens the chat with "Hi" typed, which starts the bot.
export const WHATSAPP_LINK = `https://wa.me/${digits}?text=${encodeURIComponent('Hi')}`;

export const WHATSAPP_QR = '/images/whatsapp-qr.png';
