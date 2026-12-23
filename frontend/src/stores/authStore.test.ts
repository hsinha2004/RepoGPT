import { beforeEach, expect, it } from "vitest";
import { queryClient } from "../api/queryClient";
import { useAuthStore, type User } from "./authStore";

const user = (id: string): User => ({ id, email: `${id}@example.com`, name: id, role: "user", is_active: true });
const cached = () => queryClient.getQueryData(["repos"]);

beforeEach(() => {
  useAuthStore.getState().setUser(user("ada"));
  queryClient.setQueryData(["repos"], ["secret-project"]);
});

it("keeps the loaded data when the same person's profile changes", () => {
  useAuthStore.getState().setUser({ ...user("ada"), name: "Ada L." });
  expect(cached()).toEqual(["secret-project"]);
});

it("forgets the loaded data on sign-out and when another person signs in", () => {
  useAuthStore.getState().logout();
  expect(cached()).toBeUndefined();

  useAuthStore.getState().setUser(user("ada"));
  queryClient.setQueryData(["repos"], ["secret-project"]);
  useAuthStore.getState().setUser(user("bob"));
  expect(cached()).toBeUndefined();
});
