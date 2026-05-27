import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Sparkles, Eye, EyeOff, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import { useAuthStore } from "@/store/authStore";
import { authApi } from "@/services/api";
import { jwtDecode } from "jwt-decode";

const loginSchema = z.object({
  email: z.string().email("Invalid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginForm = z.infer<typeof loginSchema>;

const Login = () => {
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  const onSubmit = async (data: LoginForm) => {
    setIsLoading(true);
    try {
      const res = await authApi.login({
        email: data.email,
        password: data.password,
      });

      const token = res.data.access_token;
      
      // Pass token explicitly to me() so it doesn't fail with 401
      authApi.me(token).then(async (meRes: any) => {
          const userObj = { 
            id: meRes.data.user_id, 
            email: meRes.data.email, 
            full_name: meRes.data.full_name || "User", 
            created_at: new Date().toISOString() 
          };
          
          let org: any = { id: "default", name: "Default Org", slug: "default", plan: "free", created_at: new Date().toISOString() };
          if (meRes.data.memberships && meRes.data.memberships.length > 0) {
            const firstMem = meRes.data.memberships[0];
            org = {
              id: firstMem.org_public_id,
              name: firstMem.org_name,
              slug: firstMem.org_name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
              plan: "pro",
              created_at: new Date().toISOString()
            };
          }

          setAuth(userObj, org, token);
          toast.success(`Welcome back, ${userObj.full_name}!`);
          navigate("/dashboard");
      }).catch((meErr) => {
          console.error("Failed to fetch user context", meErr);
          // Fallback if me endpoint fails for any reason
          const decoded: any = jwtDecode(token);
          setAuth(
            { id: decoded.sub, email: decoded.email, full_name: "User", created_at: new Date().toISOString() },
            { id: "default", name: "Default Org", slug: "default", plan: "free", created_at: new Date().toISOString() },
            token
          );
          toast.success("Welcome back!");
          navigate("/dashboard");
      });
      
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "Invalid credentials. Please try again.");
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-6">
      <div className="w-full max-w-md space-y-8">
        <div className="text-center space-y-2">
          <Link to="/" className="inline-flex items-center gap-2 mb-6">
            <Sparkles className="h-6 w-6 text-primary" />
            <span className="font-bold text-lg text-foreground">Talking BI</span>
          </Link>
          <h1 className="text-2xl font-bold text-foreground">Welcome back</h1>
          <p className="text-muted-foreground text-sm">Sign in to your account to continue</p>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="glass-card p-6 space-y-5">
          <div className="space-y-2">
            <Label htmlFor="email">Email</Label>
            <Input
              id="email"
              type="email"
              placeholder="you@company.com"
              {...register("email")}
              className="bg-muted/50 border-border"
            />
            {errors.email && <p className="text-xs text-destructive">{errors.email.message}</p>}
          </div>

          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <div className="relative">
              <Input
                id="password"
                type={showPassword ? "text" : "password"}
                placeholder="••••••••"
                {...register("password")}
                className="bg-muted/50 border-border pr-10"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {errors.password && <p className="text-xs text-destructive">{errors.password.message}</p>}
          </div>

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Checkbox
                id="remember"
                checked={rememberMe}
                onCheckedChange={(c) => setRememberMe(c as boolean)}
              />
              <Label htmlFor="remember" className="text-sm text-muted-foreground cursor-pointer">
                Remember me
              </Label>
            </div>
            <button type="button" className="text-sm text-primary hover:text-primary/80 transition-colors">
              Forgot password?
            </button>
          </div>

          <Button type="submit" className="w-full bg-primary text-primary-foreground hover:bg-primary/90" disabled={isLoading}>
            {isLoading ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : null}
            Sign in
          </Button>
        </form>

        <p className="text-center text-sm text-muted-foreground">
          Don't have an account?{" "}
          <Link to="/register" className="text-primary hover:text-primary/80 font-medium">
            Sign up
          </Link>
        </p>
      </div>
    </div>
  );
};

export default Login;
