import { Component } from 'react';
import { useTranslation } from 'react-i18next';

// A page file that failed to download stays failed until the browser reloads,
// so "Try Again" reloads instead of only drawing the same page again.
const reload = () => window.location.reload();

function ErrorFallback() {
  const { t } = useTranslation();
  return (
    <div className="min-h-screen flex items-center justify-center bg-bg-soft px-4">
      <div className="max-w-md w-full text-center">
        <div className="text-5xl mb-4">&#9888;</div>
        <h2 className="text-xl font-bold text-primary-navy mb-2">{t('Something went wrong')}</h2>
        <p className="text-ink-soft text-sm mb-6">
          {t('An unexpected error occurred while loading this page.')}
        </p>
        <button
          onClick={reload}
          className="rounded-btn bg-primary px-6 py-2.5 text-sm font-bold text-white hover:bg-primary-dark transition-colors"
        >
          {t('Try Again')}
        </button>
      </div>
    </div>
  );
}

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidUpdate(previous) {
    if (this.state.hasError && previous.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false });
    }
  }

  render() {
    if (this.state.hasError) {
      return <ErrorFallback />;
    }
    return this.props.children;
  }
}
