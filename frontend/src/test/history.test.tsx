import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import { ApiError } from "../api/client";
import { ANSWER, fakeApi } from "./fixtures";

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  window.location.hash = "ask";
});

async function askOnce(query = vi.fn().mockResolvedValue(ANSWER)) {
  const view = render(<App api={fakeApi({ query })} />);
  await userEvent.type(await screen.findByLabelText("Question"), "What is the hotel limit?");
  await userEvent.click(screen.getByRole("button", { name: "Ask question" }));
  await screen.findByRole("heading", { name: "Answer" });
  return view;
}

describe("answers asked before", () => {
  it("can be reopened after a reload without asking again, with the review decisions", async () => {
    const first = await askOnce();
    const state = screen.getAllByRole("combobox").find((box) => box.querySelector('option[value="confirmed"]'));
    await userEvent.selectOptions(state as HTMLElement, "confirmed");
    first.unmount();

    const query = vi.fn();
    render(<App api={fakeApi({ query })} />);
    await userEvent.click(await screen.findByRole("button", { name: /What is the hotel limit\?.*reviewed/ }));
    expect(await screen.findByRole("heading", { name: "Answer" })).toBeInTheDocument();
    expect(query).not.toHaveBeenCalled();
    expect(screen.getByText(/shown as it was given/)).toBeInTheDocument();
    const again = screen.getAllByRole("combobox").find((box) => box.querySelector('option[value="confirmed"]'));
    expect(again).toHaveValue("confirmed");
  });

  it("stay in the tab unless the user keeps them, and never mix workspaces", async () => {
    const first = await askOnce();
    expect(localStorage.getItem("groundedai.answers.default")).toBeNull();
    await userEvent.click(screen.getByText(/Recent questions/));
    await userEvent.click(screen.getByLabelText("Keep after closing this tab"));
    expect(localStorage.getItem("groundedai.answers.default")).toContain("hotel limit");
    expect(sessionStorage.getItem("groundedai.answers.default")).toBeNull();
    first.unmount();

    const other = vi.fn().mockResolvedValue({ tenant: "beta", role: "member", auth_required: true });
    render(<App api={fakeApi({ whoami: other })} />);
    await waitFor(() => expect(other).toHaveBeenCalled());
    expect(screen.queryByText(/hotel limit\?/)).not.toBeInTheDocument();
  });

  it("can be cleared", async () => {
    await askOnce();
    await userEvent.click(screen.getByText(/Recent questions/));
    await userEvent.click(screen.getByRole("button", { name: "Clear the list" }));
    expect(screen.queryByText(/Recent questions/)).not.toBeInTheDocument();
    expect(sessionStorage.getItem("groundedai.answers.default")).toBeNull();
  });
});

describe("uploading several files", () => {
  it("gives each file its own result and goes on after a refused one", async () => {
    window.location.hash = "documents";
    const uploadDocument = vi.fn().mockImplementation((file: File) =>
      file.name === "b.pdf"
        ? Promise.reject(new ApiError(409, "duplicate_document", "This document is already indexed."))
        : Promise.resolve({}),
    );
    render(<App api={fakeApi({ uploadDocument })} />);
    const input = await screen.findByLabelText("Choose files");
    const pdf = (name: string) => new File(["%PDF-1.7"], name, { type: "application/pdf" });
    await userEvent.upload(input, [pdf("a.pdf"), pdf("b.pdf"), pdf("c.pdf"), new File([""], "empty.pdf")]);
    expect(screen.getByText("The file is empty.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Upload 3 files" }));
    await waitFor(() => expect(uploadDocument).toHaveBeenCalledTimes(3));
    await waitFor(() => expect(screen.getAllByText("Uploaded")).toHaveLength(2));
    expect(screen.getByText("This document is already indexed.")).toBeInTheDocument();
  });

  it("waits and goes on when the server asks for a pause", async () => {
    window.location.hash = "documents";
    const uploadDocument = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(429, "rate_limited", "Too many requests.", null, { retry_after_s: 0.05 }))
      .mockResolvedValue({});
    render(<App api={fakeApi({ uploadDocument })} />);
    await userEvent.upload(await screen.findByLabelText("Choose files"), new File(["x"], "a.txt", { type: "text/plain" }));
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await waitFor(() => expect(screen.getByText("Uploaded")).toBeInTheDocument());
    expect(uploadDocument).toHaveBeenCalledTimes(2);
  });
});
