import { forwardRef } from 'react';

const variants = {
  primary:
    'bg-[#2B62F6] text-white hover:bg-[#1E50D8] shadow-[0_2px_10px_rgba(43,98,246,0.22)]',
  secondary:
    'bg-white text-slate-700 border border-slate-200 hover:bg-slate-50 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)]',
  ghost:
    'bg-transparent text-slate-600 border border-slate-200/80 hover:bg-slate-100/80 hover:text-slate-900',
  success:
    'bg-emerald-600 text-white hover:bg-emerald-700 shadow-sm',
  danger:
    'bg-rose-600 text-white hover:bg-rose-700 shadow-sm',
  link: 'bg-transparent text-[#2B62F6] hover:text-[#1E50D8] underline-offset-4 hover:underline',
};

const sizes = {
  sm: 'px-3.5 py-1.5 text-xs',
  md: 'px-5 py-2.5 text-sm',
  lg: 'px-6 py-3 text-base',
};

const Button = forwardRef(function Button(
  { children, variant = 'primary', size = 'md', className = '', loading = false, disabled, type = 'button', ...props },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 font-semibold rounded-full transition-all duration-150 active:scale-[0.98] cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    >
      {loading && (
        <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
        </svg>
      )}
      {children}
    </button>
  );
});

export default Button;
