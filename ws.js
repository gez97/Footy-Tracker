export function connectFixtureWS(fixtureId, onMessage) {
  const url = `ws://127.0.0.1:8000/ws/fixture/${fixtureId}`; // change for device
  const ws = new WebSocket(url);
  ws.onmessage = (evt) => {
    try { onMessage(JSON.parse(evt.data)); } catch(e){}
  };
  return ws;
}
