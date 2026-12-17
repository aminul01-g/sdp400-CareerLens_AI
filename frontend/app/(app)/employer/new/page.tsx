"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingRows } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { useAuth } from "@/components/providers/AuthProvider";
import { JobPostingForm } from "@/features/admin/JobPostingForm";

export default function NewEmployerPostingPage() {
  const router = useRouter();
  const { user, isLoading } = useAuth();

  if (isLoading) return <LoadingRows count={3} />;

  if (user?.role !== "employer") {
    return (
      <div className="space-y-4">
        <PageHeader title="New job posting" />
        <Alert>
          <AlertDescription>Only employer accounts can submit job postings.</AlertDescription>
        </Alert>
        <Button asChild variant="outline"><Link href="/dashboard">Back to dashboard</Link></Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/employer"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> My postings</Link>
      </Button>
      <PageHeader
        title="New job posting"
        description="Fill in the role. Your submission goes to an administrator for review before it appears on the public board."
      />
      <Card>
        <CardHeader>
          <CardTitle>Posting details</CardTitle>
          <CardDescription>Everything a candidate sees on the board — title, company, pay, deadline and how to apply.</CardDescription>
        </CardHeader>
        <CardContent>
          <JobPostingForm
            variant="employer"
            onSaved={(id) => router.push(`/employer/postings/${id}`)}
          />
        </CardContent>
      </Card>
    </div>
  );
}
