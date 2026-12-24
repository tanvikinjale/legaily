import { act, renderHook } from "@testing-library/react";
import useDraftAutosave from "./useDraftAutosave";
import { authFetch } from "./client";

jest.mock("./client", () => ({ authFetch: jest.fn() }));

const reply = (status, body) => ({
  ok: status < 400,
  status,
  json: async () => body,
});
const sent = (call) => JSON.parse(authFetch.mock.calls[call][1].body);
const wait = (ms) =>
  act(async () => {
    jest.advanceTimersByTime(ms);
    // Let the promises of a save finish.
    for (let i = 0; i < 20; i++) await Promise.resolve();
  });

let ids = 0;
beforeEach(() => {
  jest.useFakeTimers();
  authFetch.mockReset();
  Object.defineProperty(window, "crypto", {
    configurable: true,
    value: { randomUUID: () => `id-${++ids}` },
  });
});
afterEach(() => jest.useRealTimers());

const start = () => {
  const onSaved = jest.fn();
  const hook = renderHook(() => useDraftAutosave(onSaved));
  act(() => void hook.result.current.open({ name: "Notice", content: "To," }));
  return { ...hook, onSaved };
};

test("opening a template saves nothing; the first change creates a draft", async () => {
  authFetch.mockResolvedValue(reply(200, { id: "x", revision: 1 }));
  const { result, onSaved } = start();
  await wait(5000);
  expect(authFetch).not.toHaveBeenCalled();

  act(() => result.current.change({ content: "To, A" }));
  act(() => result.current.change({ content: "To, AB" }));
  await wait(2000);

  expect(authFetch).toHaveBeenCalledTimes(1);
  expect(sent(0)).toMatchObject({ content: "To, AB", revision: 0 });
  expect(result.current.status).toBe("saved");
  expect(onSaved).toHaveBeenCalledTimes(1);
});

test("text typed during a save goes out next, one save at a time", async () => {
  const finish = [];
  authFetch.mockImplementation(() => new Promise((resolve) => finish.push(resolve)));
  const { result } = start();
  act(() => result.current.change({ content: "one" }));
  await wait(2000);
  act(() => result.current.change({ content: "two" }));
  act(() => {
    result.current.flush();
    result.current.flush();
  });
  await wait(2000);
  expect(authFetch).toHaveBeenCalledTimes(1);

  await act(async () => finish[0](reply(200, { id: "x", revision: 1 })));
  await wait(0);
  expect(authFetch).toHaveBeenCalledTimes(2);
  expect(sent(1)).toMatchObject({ content: "two", revision: 1 });
  await act(async () => finish[1](reply(200, { id: "x", revision: 2 })));
  await wait(5000);
  expect(authFetch).toHaveBeenCalledTimes(2);
});

test("after a conflict it stops saving until the text is kept as a new draft", async () => {
  authFetch.mockResolvedValueOnce(reply(409, { error: "changed" }));
  const { result } = start();
  act(() => result.current.change({ content: "mine" }));
  await wait(2000);
  expect(result.current.status).toBe("conflict");
  act(() => result.current.change({ content: "mine too" }));
  await wait(5000);
  expect(authFetch).toHaveBeenCalledTimes(1);

  authFetch.mockResolvedValue(reply(200, { id: "y", revision: 1 }));
  await act(async () => void (await result.current.saveAsNew()));
  expect(sent(1)).toMatchObject({ name: "Notice (copy)", content: "mine too", revision: 0 });
  expect(authFetch.mock.calls[1][0]).not.toBe(authFetch.mock.calls[0][0]);
});

test("a failed save is reported and leaving the page saves what is left", async () => {
  authFetch.mockRejectedValueOnce(new Error("offline"));
  const { result, unmount } = start();
  act(() => result.current.change({ content: "text" }));
  await wait(2000);
  expect(result.current.status).toBe("error");
  expect(result.current.isUnsaved()).toBe(true);

  authFetch.mockResolvedValue(reply(200, { id: "x", revision: 1 }));
  unmount();
  await wait(0);
  expect(sent(1)).toMatchObject({ content: "text" });
});
