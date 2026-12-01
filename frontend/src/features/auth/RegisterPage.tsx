import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { Loader2, AlertCircle } from "lucide-react";
import { useAuthStore } from "../../stores/authStore";
import { setAccessToken } from "../../api/client";

const registerSchema = z
  .object({
    name: z.string().min(2, "Name must be at least 2 characters"),
    email: z.string().email("Please enter a valid email address"),
    password: z.string().min(10, "Password must be at least 10 characters"),
    confirmPassword: z.string(),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match",
    path: ["confirmPassword"],
  });

type RegisterFormData = z.infer<typeof registerSchema>;

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const returnTo = (location.state as { from?: string } | null)?.from || "/app";
  const setUser = useAuthStore((s) => s.setUser);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormData>({
    resolver: zodResolver(registerSchema),
  });

  const passwordVal = watch("password", "");

  const onSubmit = async (data: RegisterFormData) => {
    setServerError(null);
    try {
      const response = await fetch("/api/v1/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          name: data.name,
          email: data.email,
          password: data.password,
        }),
      });

      if (response.status === 429) {
        setServerError("Too many attempts from this network. Wait a minute, then try again.");
        return;
      }
      const resData = await response.json();
      if (!response.ok) {
        setServerError(resData.error?.message || "Registration failed. Please try again.");
        return;
      }

      setAccessToken(resData.access_token);
      setUser(resData.user);
      navigate(returnTo, { replace: true });
    } catch {
      setServerError("Can't reach RepoGPT right now. Check your connection and try again.");
    }
  };

  return (
    <div className="min-h-dvh bg-zinc-50 text-zinc-900 flex flex-col justify-center items-center px-4 font-sans py-12">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <Link to="/" className="inline-flex flex-col items-center gap-2 mb-4 group">
            <img
              src="/logo-mark.png"
              alt="RepoGPT Logo"
              className="h-20 object-contain drop-shadow-md transition-transform hover:scale-105"
            />
            <span className="font-bold text-2xl tracking-tight text-zinc-950">
              Repo<span className="text-emerald-700">GPT</span>
            </span>
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">Create your account</h1>
          <p className="text-sm text-zinc-600 mt-1 text-pretty">
            Understand any codebase by asking questions about it
          </p>
        </div>

        <div className="bg-white border border-zinc-200 rounded-xl p-7 shadow-overlay">
          {serverError && (
            <div role="alert" className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 flex items-center gap-2 text-sm text-red-700">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label htmlFor="register-full-name" className="block text-xs font-medium text-zinc-700 mb-1.5">
                Full name
              </label>
              <input id="register-full-name"
                type="text"
                {...register("name")}
                aria-invalid={errors.name ? true : undefined}
                aria-describedby={errors.name ? "register-name-error" : undefined}
                placeholder="Ada Lovelace"
                className="w-full bg-zinc-50 border border-zinc-200 focus:bg-white focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg px-3 py-2 text-sm text-zinc-900 placeholder-zinc-500 outline-none transition-all"
              />
              {errors.name && (
                <p id="register-name-error" className="mt-1 text-xs text-red-700">{errors.name.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="register-email-address" className="block text-xs font-medium text-zinc-700 mb-1.5">
                Email address
              </label>
              <input id="register-email-address"
                type="email"
                {...register("email")}
                aria-invalid={errors.email ? true : undefined}
                aria-describedby={errors.email ? "register-email-error" : undefined}
                placeholder="name@example.com"
                className="w-full bg-zinc-50 border border-zinc-200 focus:bg-white focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg px-3 py-2 text-sm text-zinc-900 placeholder-zinc-500 outline-none transition-all"
              />
              {errors.email && (
                <p id="register-email-error" className="mt-1 text-xs text-red-700">{errors.email.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="register-password" className="block text-xs font-medium text-zinc-700 mb-1.5">
                Password
              </label>
              <input id="register-password"
                type="password"
                {...register("password")}
                aria-invalid={errors.password ? true : undefined}
                aria-describedby={errors.password ? "register-password-error" : undefined}
                placeholder="At least 10 characters"
                className="w-full bg-zinc-50 border border-zinc-200 focus:bg-white focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg px-3 py-2 text-sm text-zinc-900 placeholder-zinc-500 outline-none transition-all"
              />
              {errors.password && (
                <p id="register-password-error" className="mt-1 text-xs text-red-700">{errors.password.message}</p>
              )}

              {/* Password strength indicator */}
              <div className="mt-2 flex items-center gap-1.5">
                <div
                  className={`h-1 flex-1 rounded-full transition-all ${
                    passwordVal.length >= 10 ? "bg-green-700" : "bg-zinc-200"
                  }`}
                />
                <div
                  className={`h-1 flex-1 rounded-full transition-all ${
                    passwordVal.length >= 14 ? "bg-green-700" : "bg-zinc-200"
                  }`}
                />
                <div
                  className={`h-1 flex-1 rounded-full transition-all ${
                    /[A-Z]/.test(passwordVal) && /[0-9]/.test(passwordVal) && passwordVal.length >= 10
                      ? "bg-green-700"
                      : "bg-zinc-200"
                  }`}
                />
              </div>
            </div>

            <div>
              <label htmlFor="register-confirm-password" className="block text-xs font-medium text-zinc-700 mb-1.5">
                Confirm password
              </label>
              <input id="register-confirm-password"
                type="password"
                {...register("confirmPassword")}
                aria-invalid={errors.confirmPassword ? true : undefined}
                aria-describedby={errors.confirmPassword ? "register-confirmPassword-error" : undefined}
                placeholder="Re-enter password"
                className="w-full bg-zinc-50 border border-zinc-200 focus:bg-white focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg px-3 py-2 text-sm text-zinc-900 placeholder-zinc-500 outline-none transition-all"
              />
              {errors.confirmPassword && (
                <p id="register-confirmPassword-error" className="mt-1 text-xs text-red-700">
                  {errors.confirmPassword.message}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full mt-2 bg-emerald-700 hover:bg-emerald-800 text-white font-medium py-2.5 rounded-lg text-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50 shadow-md shadow-emerald-600/20 cursor-pointer"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Creating account...
                </>
              ) : (
                "Create account"
              )}
            </button>
          </form>

          <div className="mt-6 pt-6 border-t border-zinc-200 text-center text-xs text-zinc-600">
            Already have an account?{" "}
            <Link to="/login" className="text-emerald-700 hover:text-emerald-800 font-semibold">
              Sign in
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
