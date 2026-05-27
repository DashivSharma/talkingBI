import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Sparkles, Eye, EyeOff, Loader2, Check, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import { useAuthStore } from "@/store/authStore";
import { authApi } from "@/services/api";
import { jwtDecode } from "jwt-decode";

const registerSchema = z
  .object({
    company_name: z.string().min(2, "Company name is required"),
    company_slug: z.string().min(2, "Company slug is required").regex(/^[a-z0-9-]+$/, "Only lowercase letters, numbers, and hyphens"),
    admin_full_name: z.string().min(2, "Full name is required"),
    admin_email: z.string().email("Invalid email"),
    password: z.string().min(8, "Minimum 8 characters"),
    confirm_password: z.string(),
    terms: z.boolean().refine((v) => v, "You must accept the terms"),
  })
  .refine((d) => d.password === d.confirm_password, {
    message: "Passwords don't match",
    path: ["confirm_password"],
  });

type RegisterForm = z.infer<typeof registerSchema>;

const strengthChecks = (pw: string) => [
  { label: "8+ characters", met: pw.length >= 8 },
  { label: "Uppercase", met: /[A-Z]/.test(pw) },
  { label: "Number", met: /\d/.test(pw) },
  { label: "Special char", met: /[^A-Za-z0-9]/.test(pw) },
];

const Register = () => {
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<RegisterForm>({ resolver: zodResolver(registerSchema), defaultValues: { terms: false } });

  const password = watch("password", "");
  const checks = strengthChecks(password);
  const strength = checks.filter((c) => c.met).length;

  const onSubmit = async (data: RegisterForm) => {
    setIsLoading(true);
    try {
      const regRes = await authApi.register({
        company_name: data.company_name,
        company_slug: data.company_slug,
        admin_email: data.admin_email,
        admin_password: data.password,
        admin_full_name: data.admin_full_name,
      });

      const loginRes = await authApi.login({
        email: data.admin_email,
        password: data.password,
      });

      const token = loginRes.data.access_token;
      const decoded: any = jwtDecode(token);

      setAuth(
        { id: decoded.sub || "1", email: decoded.email || data.admin_email, full_name: data.admin_full_name, created_at: new Date().toISOString() },
        { id: regRes.data.org_id, name: data.company_name, slug: data.company_slug, plan: "free", created_at: new Date().toISOString() },
        token
      );
      toast.success("Account created successfully!");
      navigate("/dashboard");
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "Registration failed. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleNameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const name = e.target.value;
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    setValue("company_slug", slug);
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-6">
      <div className="w-full max-w-md space-y-8">
        <div className="text-center space-y-2">
          <Link to="/" className="inline-flex items-center gap-2 mb-6">
            <Sparkles className="h-6 w-6 text-primary" />
            <span className="font-bold text-lg text-foreground">Talking BI</span>
          </Link>
          <h1 className="text-2xl font-bold text-foreground">Create your account</h1>
          <p className="text-muted-foreground text-sm">Start your AI-powered analytics journey</p>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="glass-card p-6 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label>Company Name</Label>
              <Input {...register("company_name", { onChange: handleNameChange })} placeholder="Acme Inc" className="bg-muted/50 border-border" />
              {errors.company_name && <p className="text-xs text-destructive">{errors.company_name.message}</p>}
            </div>
            <div className="space-y-2">
              <Label>Slug</Label>
              <Input {...register("company_slug")} placeholder="acme-inc" className="bg-muted/50 border-border" />
              {errors.company_slug && <p className="text-xs text-destructive">{errors.company_slug.message}</p>}
            </div>
          </div>

          <div className="space-y-2">
            <Label>Full Name</Label>
            <Input {...register("admin_full_name")} placeholder="John Doe" className="bg-muted/50 border-border" />
            {errors.admin_full_name && <p className="text-xs text-destructive">{errors.admin_full_name.message}</p>}
          </div>

          <div className="space-y-2">
            <Label>Email</Label>
            <Input type="email" {...register("admin_email")} placeholder="john@acme.com" className="bg-muted/50 border-border" />
            {errors.admin_email && <p className="text-xs text-destructive">{errors.admin_email.message}</p>}
          </div>

          <div className="space-y-2">
            <Label>Password</Label>
            <div className="relative">
              <Input
                type={showPassword ? "text" : "password"}
                {...register("password")}
                placeholder="••••••••"
                className="bg-muted/50 border-border pr-10"
              />
              <button type="button" onClick={() => setShowPassword(!showPassword)} className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground">
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {password && (
              <div className="space-y-2 pt-1">
                <div className="flex gap-1">
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} className={`h-1 flex-1 rounded-full transition-colors ${i <= strength ? (strength <= 2 ? "bg-warning" : "bg-success") : "bg-muted"}`} />
                  ))}
                </div>
                <div className="grid grid-cols-2 gap-1">
                  {checks.map(({ label, met }) => (
                    <span key={label} className={`text-[10px] flex items-center gap-1 ${met ? "text-success" : "text-muted-foreground"}`}>
                      {met ? <Check className="h-2.5 w-2.5" /> : <X className="h-2.5 w-2.5" />}
                      {label}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="space-y-2">
            <Label>Confirm Password</Label>
            <Input type="password" {...register("confirm_password")} placeholder="••••••••" className="bg-muted/50 border-border" />
            {errors.confirm_password && <p className="text-xs text-destructive">{errors.confirm_password.message}</p>}
          </div>

          <div className="flex items-start gap-2">
            <Checkbox id="terms" checked={watch("terms")} onCheckedChange={(c) => setValue("terms", c as boolean)} className="mt-0.5" />
            <Label htmlFor="terms" className="text-xs text-muted-foreground cursor-pointer leading-relaxed">
              I agree to the Terms of Service and Privacy Policy
            </Label>
          </div>
          {errors.terms && <p className="text-xs text-destructive">{errors.terms.message}</p>}

          <Button type="submit" className="w-full bg-primary text-primary-foreground hover:bg-primary/90" disabled={isLoading}>
            {isLoading ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : null}
            Create Account
          </Button>
        </form>

        <p className="text-center text-sm text-muted-foreground">
          Already have an account?{" "}
          <Link to="/login" className="text-primary hover:text-primary/80 font-medium">Sign in</Link>
        </p>
      </div>
    </div>
  );
};

export default Register;
