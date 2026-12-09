import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Shield, Lock } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { FormField, Input } from "../../components/ui/FormField";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError } from "../../lib/apiClient";
import { useAuth } from "./AuthContext";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

const registerSchema = loginSchema.extend({
  fullName: z.string().min(2, "Full name must be at least 2 characters."),
  password: z
    .string()
    .min(10, "Password must be at least 10 characters.")
    .regex(/[A-Za-z]/, "Password must include a letter.")
    .regex(/\d/, "Password must include a digit."),
});

type LoginFormValues = z.infer<typeof loginSchema>;
type RegisterFormValues = z.infer<typeof registerSchema>;

export function LoginPage() {
  const { login, registerDev, authConfig } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [submitError, setSubmitError] = useState<string | null>(null);

  const loginForm = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const registerForm = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { email: "", fullName: "", password: "" },
  });

  const onLoginSubmit = async (values: LoginFormValues) => {
    setSubmitError(null);
    try {
      await login(values.email, values.password);
      navigate("/", { replace: true });
    } catch (err) {
      setSubmitError(
        err instanceof ApiClientError ? err.message : "Unable to reach authentication service.",
      );
    }
  };

  const onRegisterSubmit = async (values: RegisterFormValues) => {
    setSubmitError(null);
    try {
      await registerDev(values.email, values.fullName, values.password);
      navigate("/", { replace: true });
    } catch (err) {
      setSubmitError(
        err instanceof ApiClientError ? err.message : "Unable to register development account.",
      );
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-border bg-surface text-brand">
            <Shield className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-text-primary">
              ReconTact Matrix
            </h1>
            <p className="text-xs text-text-secondary">
              Authorized Web &amp; API Security Assessment Platform
            </p>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-text-secondary" aria-hidden="true" />
              {mode === "login" ? "Operator Sign In" : "Development Account Registration"}
            </CardTitle>
            {authConfig?.devRegistrationEnabled && (
              <button
                type="button"
                onClick={() => {
                  setSubmitError(null);
                  setMode(mode === "login" ? "register" : "login");
                }}
                className="text-xs text-brand hover:underline"
              >
                {mode === "login" ? "Dev Register" : "Back to Sign In"}
              </button>
            )}
          </CardHeader>

          <CardContent className="space-y-4">
            {submitError && <ErrorState title="Authentication Error" message={submitError} />}
            {authConfig?.initialAdminRequired && (
              <p className="rounded border border-status-medium/40 bg-status-medium/10 px-3 py-2 text-xs text-text-secondary">
                Initial administrator setup is required. Contact the deployment operator.
              </p>
            )}

            {mode === "login" ? (
              <form onSubmit={loginForm.handleSubmit(onLoginSubmit)} className="space-y-4" noValidate>
                <FormField
                  id="login-email"
                  label="Email"
                  error={loginForm.formState.errors.email?.message}
                >
                  <Input
                    id="login-email"
                    type="email"
                    autoComplete="email"
                    placeholder="operator@recontact.dev"
                    hasError={Boolean(loginForm.formState.errors.email)}
                    {...loginForm.register("email")}
                  />
                </FormField>

                <FormField
                  id="login-password"
                  label="Password"
                  error={loginForm.formState.errors.password?.message}
                >
                  <Input
                    id="login-password"
                    type="password"
                    autoComplete="current-password"
                    placeholder="••••••••••••"
                    hasError={Boolean(loginForm.formState.errors.password)}
                    {...loginForm.register("password")}
                  />
                </FormField>

                <Button
                  type="submit"
                  className="w-full"
                  loading={loginForm.formState.isSubmitting}
                >
                  Sign In
                </Button>
              </form>
            ) : (
              <form
                onSubmit={registerForm.handleSubmit(onRegisterSubmit)}
                className="space-y-4"
                noValidate
              >
                <p className="rounded border border-border bg-surface px-3 py-2 text-xs text-text-secondary">
                  Development-only endpoint. Active only when{" "}
                  <code className="font-mono text-text-primary">ALLOW_DEV_REGISTRATION=true</code>.
                </p>

                <FormField
                  id="reg-name"
                  label="Full Name"
                  error={registerForm.formState.errors.fullName?.message}
                >
                  <Input
                    id="reg-name"
                    type="text"
                    placeholder="Security Analyst"
                    hasError={Boolean(registerForm.formState.errors.fullName)}
                    {...registerForm.register("fullName")}
                  />
                </FormField>

                <FormField
                  id="reg-email"
                  label="Email"
                  error={registerForm.formState.errors.email?.message}
                >
                  <Input
                    id="reg-email"
                    type="email"
                    placeholder="analyst@recontact.dev"
                    hasError={Boolean(registerForm.formState.errors.email)}
                    {...registerForm.register("email")}
                  />
                </FormField>

                <FormField
                  id="reg-password"
                  label="Password"
                  hint="Minimum 10 characters with at least one letter and one digit."
                  error={registerForm.formState.errors.password?.message}
                >
                  <Input
                    id="reg-password"
                    type="password"
                    placeholder="••••••••••••"
                    hasError={Boolean(registerForm.formState.errors.password)}
                    {...registerForm.register("password")}
                  />
                </FormField>

                <Button
                  type="submit"
                  className="w-full"
                  loading={registerForm.formState.isSubmitting}
                >
                  Create Dev Account
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        <p className="text-center text-xs text-text-muted">
          Authorized security assessment use only. All operator actions are auditable.
        </p>
      </div>
    </div>
  );
}
