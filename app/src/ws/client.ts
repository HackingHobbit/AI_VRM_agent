import { ClientEvent, ServerEvent } from "../protocol/events";

export type WsHandler = (event: ServerEvent) => void;
export type ConnectionListener = (connected: boolean) => void;

export class WsClient {
  private readonly url: string;
  private readonly handler: WsHandler;
  private readonly onConnectionChange: ConnectionListener;
  private socket: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelayMs = 250;
  private closed = false;

  constructor(url: string, handler: WsHandler, onConnectionChange: ConnectionListener) {
    this.url = url;
    this.handler = handler;
    this.onConnectionChange = onConnectionChange;
  }

  start(): void {
    this.closed = false;
    this.connect();
  }

  stop(): void {
    this.closed = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.socket?.close();
    this.socket = null;
  }

  send(event: ClientEvent): void {
    // Client-side parse catches typos before they hit the wire.
    const parsed = ClientEvent.safeParse(event);
    if (!parsed.success) {
      console.error("refusing to send invalid event", parsed.error.format());
      return;
    }
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(parsed.data));
    } else {
      console.warn("ws not open, dropping", event.type);
    }
  }

  private connect(): void {
    const sock = new WebSocket(this.url);
    this.socket = sock;

    sock.onopen = () => {
      this.reconnectDelayMs = 250;
      this.onConnectionChange(true);
      this.send({ type: "hello", payload: { client_version: "0.1.0-phase0" } });
    };

    sock.onclose = () => {
      this.onConnectionChange(false);
      this.socket = null;
      if (!this.closed) this.scheduleReconnect();
    };

    sock.onerror = (event) => {
      console.warn("ws error", event);
    };

    sock.onmessage = (msg) => {
      let raw: unknown;
      try {
        raw = JSON.parse(msg.data);
      } catch (err) {
        console.error("ws: non-JSON payload", err);
        return;
      }
      const parsed = ServerEvent.safeParse(raw);
      if (!parsed.success) {
        console.error("ws: failed to parse event", parsed.error.format(), raw);
        return;
      }
      this.handler(parsed.data);
    };
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => {
      this.reconnectDelayMs = Math.min(this.reconnectDelayMs * 2, 8000);
      this.connect();
    }, this.reconnectDelayMs);
  }
}
