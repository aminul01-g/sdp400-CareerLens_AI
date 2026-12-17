"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/shared/PageHeader";
import { JobPostingForm } from "@/features/admin/JobPostingForm";

export default function NewJobPostingPage() {
  const router = useRouter();
  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/admin/postings"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> All postings</Link>
      </Button>
      <PageHeader
        title="New job posting"
        description="Created as a draft. Review the board preview, then publish from the posting page."
      />
      <Card>
        <CardHeader>
          <CardTitle>Posting details</CardTitle>
          <CardDescription>Everything a candidate sees on the board — title, company, pay, deadline and how to apply.</CardDescription>
        </CardHeader>
        <CardContent>
          <JobPostingForm
            onSaved={(id) => router.push(`/admin/postings/${id}`)}
          />
        </CardContent>
      </Card>
    </div>
  );
}
