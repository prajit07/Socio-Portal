export function Card({ children, className = '', hover = false, padding = 'lg' }) {
  const pad = { none: '', sm: 'p-4', md: 'p-5 sm:p-6', lg: 'p-6 sm:p-7' }[padding];
  return (
    <div
      className={`bg-white border border-slate-100 rounded-3xl shadow-[0_2px_12px_rgba(15,23,42,0.03)] ${
        hover
          ? 'transition-all duration-200 hover:shadow-[0_12px_28px_rgba(43,98,246,0.09)] hover:border-blue-200/80 hover:-translate-y-0.5'
          : ''
      } ${pad} ${className}`}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className = '' }) {
  return <div className={`mb-4 ${className}`}>{children}</div>;
}

export function CardContent({ children, className = '' }) {
  return <div className={className}>{children}</div>;
}

export function CardFooter({ children, className = '' }) {
  return <div className={`mt-4 pt-4 border-t border-slate-100 ${className}`}>{children}</div>;
}

export default Card;
