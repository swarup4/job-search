import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/login/page";
import SignupPage from "@/app/signup/page";
import { toast } from "@/component/ui/toast";
import { ApiError } from "@/services";
import { login, signup } from "@/services/auth";
import { readSession } from "@/lib/session";
import { renderWithStore } from "../render";
import { router } from "../next.js";

vi.mock("@/services/auth", () => ({ login: vi.fn(), signup: vi.fn() }));
vi.mock("@/component/ui/toast", () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}));

const session = {
  token: "access-1",
  refreshToken: "refresh-1",
  user: { id: "u1", name: "Test User", email: "user@example.com", role: "" },
};

describe("login page", () => {
  it("shows validation messages and does not call the API for an empty form", async () => {
    renderWithStore(<LoginPage />);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(
      await screen.findByText("Enter your email address."),
    ).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it("flags a malformed email on blur", async () => {
    renderWithStore(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.tab();
    expect(
      await screen.findByText("That does not look like an email address."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/^Email/)).toHaveClass("border-risk-rule");
  });

  it("signs in, stores the session and goes to the board", async () => {
    login.mockResolvedValue(session);
    window.history.replaceState(null, "", "/login");
    const { store } = renderWithStore(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "user@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
    expect(login).toHaveBeenCalledWith({
      email: "user@example.com",
      password: "secret123",
    });
    expect(store.getState().auth).toEqual({
      status: "authenticated",
      user: session.user,
    });
    expect(readSession()).toEqual(session);
  });

  it("returns to the page the guard interrupted", async () => {
    login.mockResolvedValue(session);
    window.history.replaceState(null, "", "/login?next=%2Fshortlist");
    renderWithStore(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "user@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith("/shortlist"),
    );
  });

  it.each(["//evil.example", "/\\evil.example", "https://evil.example"])(
    "goes to the board instead of another site (%s)",
    async (next) => {
      login.mockResolvedValue(session);
      window.history.replaceState(
        null,
        "",
        `/login?next=${encodeURIComponent(next)}`,
      );
      renderWithStore(<LoginPage />);
      await userEvent.type(screen.getByLabelText("Email"), "user@example.com");
      await userEvent.type(screen.getByLabelText("Password"), "secret123");
      await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
      await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
    },
  );

  it("shows the server's message on bad credentials and stays put", async () => {
    login.mockRejectedValue(
      new ApiError("Invalid email or password.", { status: 401 }),
    );
    const { store } = renderWithStore(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "user@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("Invalid email or password."),
    );
    expect(router.replace).not.toHaveBeenCalled();
    expect(store.getState().auth.status).toBe("unknown");
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("uses a generic message for an unexpected failure", async () => {
    login.mockRejectedValue(new Error("boom"));
    renderWithStore(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "user@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("Could not sign you in."),
    );
  });

  it("reveals and hides the password", async () => {
    renderWithStore(<LoginPage />);
    expect(screen.getByLabelText("Password")).toHaveAttribute(
      "type",
      "password",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Show password" }),
    );
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "text");
    await userEvent.click(
      screen.getByRole("button", { name: "Hide password" }),
    );
    expect(screen.getByLabelText("Password")).toHaveAttribute(
      "type",
      "password",
    );
  });

  it("links to signup", () => {
    renderWithStore(<LoginPage />);
    expect(screen.getByRole("link", { name: "Create one" })).toHaveAttribute(
      "href",
      "/signup",
    );
  });
});

describe("signup page", () => {
  async function fill({
    name = "Test User",
    email = "user@example.com",
    password = "secret123",
    confirm = password,
  } = {}) {
    if (name) await userEvent.type(screen.getByLabelText("Name"), name);
    if (email) await userEvent.type(screen.getByLabelText("Email"), email);
    if (password)
      await userEvent.type(screen.getByLabelText("Password"), password);
    if (confirm)
      await userEvent.type(screen.getByLabelText("Confirm password"), confirm);
  }

  it("shows every validation message for an empty form", async () => {
    renderWithStore(<SignupPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Create account" }),
    );
    expect(await screen.findByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter a password.")).toBeInTheDocument();
    expect(screen.getByText("Type your password again.")).toBeInTheDocument();
    expect(signup).not.toHaveBeenCalled();
  });

  it("rejects a short password and a mismatched confirmation", async () => {
    renderWithStore(<SignupPage />);
    await fill({ password: "short", confirm: "different" });
    await userEvent.click(
      screen.getByRole("button", { name: "Create account" }),
    );
    expect(
      await screen.findByText("Use at least 8 characters for your password."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("The two passwords do not match."),
    ).toBeInTheDocument();
    expect(signup).not.toHaveBeenCalled();
  });

  it("creates the account without the confirmation and signs in", async () => {
    signup.mockResolvedValue(session);
    const { store } = renderWithStore(<SignupPage />);
    await fill();
    await userEvent.click(
      screen.getByRole("button", { name: "Create account" }),
    );
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
    expect(signup).toHaveBeenCalledWith({
      name: "Test User",
      email: "user@example.com",
      password: "secret123",
    });
    expect(store.getState().auth.status).toBe("authenticated");
  });

  it("shows the server's reason when the account cannot be created", async () => {
    signup.mockRejectedValue(
      new ApiError("That email is already registered.", { status: 409 }),
    );
    renderWithStore(<SignupPage />);
    await fill();
    await userEvent.click(
      screen.getByRole("button", { name: "Create account" }),
    );
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith(
        "That email is already registered.",
      ),
    );
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("reveals both password fields together", async () => {
    renderWithStore(<SignupPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Show password" }),
    );
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "text");
    expect(screen.getByLabelText("Confirm password")).toHaveAttribute(
      "type",
      "text",
    );
  });
});
