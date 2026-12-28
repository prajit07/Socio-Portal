import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

// A photo thumbnail; tapping it shows the photo large on the same page (Esc, ✕ or a tap outside closes it).
export default function PhotoPopup({ src, alt = 'Photo', className = 'h-14 w-14' }) {
  const [open, setOpen] = useState(false);
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('keydown', onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden'; // the page behind stays still
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
    };
  }, [open]);

  if (!src) return null;
  if (broken) {
    return <span className={`${className} grid shrink-0 place-items-center rounded-xl bg-white text-[10px] text-slate-400`}>No photo</span>;
  }
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="shrink-0 cursor-zoom-in" aria-label={`Show ${alt} larger`}>
        <img src={src} alt={alt} loading="lazy" onError={() => setBroken(true)} className={`${className} rounded-xl bg-white object-cover`} />
      </button>
      {open && createPortal(
        <div role="dialog" aria-modal="true" aria-label={alt} className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-4" onClick={() => setOpen(false)}>
          <button type="button" onClick={() => setOpen(false)} aria-label="Close" className="absolute right-4 top-4 rounded-full bg-white/15 p-2 text-white hover:bg-white/25">
            <X className="h-6 w-6" />
          </button>
          <img src={src} alt={alt} onClick={(e) => e.stopPropagation()} className="max-h-[90vh] max-w-[95vw] rounded-lg object-contain shadow-2xl" />
        </div>,
        document.body,
      )}
    </>
  );
}
