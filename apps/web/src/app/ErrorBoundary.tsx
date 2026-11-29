import { Component, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
}
interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div data-testid="error-boundary" className="flex min-h-dvh flex-col items-center justify-center gap-2 p-8 text-center">
          <p className="font-display text-lg font-semibold">Something went wrong</p>
          <p className="text-text-2 text-sm">{this.state.error.message}</p>
        </div>
      );
    }
    return this.props.children;
  }
}
