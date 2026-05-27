import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Sparkles } from "lucide-react";

const Index = () => {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background">
      <div className="text-center space-y-4">
        <Sparkles className="h-10 w-10 text-primary mx-auto" />
        <h1 className="text-2xl font-bold text-foreground">Talking BI</h1>
        <Link to="/">
          <Button className="bg-primary text-primary-foreground">Go to Landing</Button>
        </Link>
      </div>
    </div>
  );
};

export default Index;
