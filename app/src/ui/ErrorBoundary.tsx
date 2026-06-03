import React from "react";

interface State {
  error: Error | null;
}

interface Props {
  label: string;
  children: React.ReactNode;
}

// Plain React error boundary. Lets a crash inside one panel (typically the
// Live2D adapter) fail visibly without taking down the whole UI.
export class ErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error(`[ErrorBoundary:${this.props.label}]`, error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="error-boundary">
          <strong>{this.props.label} crashed</strong>
          <pre>{this.state.error.message}</pre>
          <button
            type="button"
            onClick={() => this.setState({ error: null })}
          >
            retry
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
