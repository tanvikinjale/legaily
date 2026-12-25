let gcal;
const answer = (status, body = {}) => ({ ok: status < 400, status, json: async () => body });
const sent = (n) => {
  const [url, options] = global.fetch.mock.calls[n];
  return { method: options.method, path: url.split("/primary")[1], body: JSON.parse(options.body) };
};
const hearing = { hearingId: "abc123", title: "CS 1", description: "", date: "2026-12-31" };

beforeEach(async () => {
  jest.resetModules();
  process.env.REACT_APP_GOOGLE_CLIENT_ID = "test";
  localStorage.clear();
  window.google = {
    accounts: {
      oauth2: {
        revoke: () => {},
        initTokenClient: () => {
          const client = {
            requestAccessToken: () => client.callback({ access_token: "t", expires_in: 3600 }),
          };
          return client;
        },
      },
    },
  };
  global.fetch = jest.fn();
  gcal = require("./googleCalendar");
  gcal.setAccount("me");
  await gcal.connect();
});

test("a hearing with no time is an all-day event under its own id", async () => {
  global.fetch.mockResolvedValue(answer(200, { id: "abc123" }));
  expect(await gcal.saveEvent({ ...hearing, time: "" })).toBe("abc123");

  const { method, body } = sent(0);
  expect(method).toBe("POST");
  expect(body).toMatchObject({ id: "abc123", start: { date: "2026-12-31" }, end: { date: "2027-01-01" } });
  expect(body.start).not.toHaveProperty("dateTime");
});

test("an existing event is updated, clearing the old kind of date", async () => {
  global.fetch.mockResolvedValue(answer(200, { id: "g1" }));
  await gcal.saveEvent({ ...hearing, eventId: "g1", time: "23:30" });

  const { method, path, body } = sent(0);
  expect([method, path]).toEqual(["PATCH", "/events/g1"]);
  expect(body.start).toMatchObject({ dateTime: "2026-12-31T23:30:00", date: null });
  expect(body.end.dateTime).toBe("2027-01-01T00:30:00");
});

test("a second send of a new hearing updates it instead of copying it", async () => {
  global.fetch.mockResolvedValueOnce(answer(409)).mockResolvedValueOnce(answer(200, { id: "abc123" }));
  await gcal.saveEvent({ ...hearing, time: "10:00" });

  expect(sent(1)).toMatchObject({ method: "PATCH", path: "/events/abc123" });
});

test("an event missing from this Google account is made again", async () => {
  global.fetch.mockResolvedValueOnce(answer(404)).mockResolvedValueOnce(answer(200, { id: "abc123" }));
  expect(await gcal.saveEvent({ ...hearing, eventId: "gone", time: "" })).toBe("abc123");
});

test("another Legaily account doesn't get this one's Google Calendar", () => {
  expect([gcal.isConnected(), gcal.wasConnected()]).toEqual([true, true]);
  gcal.setAccount("someone-else");
  expect([gcal.isConnected(), gcal.wasConnected()]).toEqual([false, false]);
});
