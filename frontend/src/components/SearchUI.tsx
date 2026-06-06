"use client";

import { useState } from "react";
import { Search, MapPin, Briefcase, ChevronRight, Zap, Building2, Send } from "lucide-react";

type Job = {
  title: string;
  company: string;
  location: string;
  url: string;
  type: string;
  source: string;
};

export default function SearchUI() {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const [applyingTo, setApplyingTo] = useState<string | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    
    setLoading(true);
    setError("");
    try {
      // In a real app, this points to our FastAPI backend.
      // E.g., const res = await fetch(`http://localhost:8000/api/search?query=${encodeURIComponent(query)}`);
      // For now, if backend isn't up, we mock or use relative path if next.js proxy is setup.
      // Let's assume Next.js rewrites /api to localhost:8000/api or we just fetch it directly.
      const res = await fetch(`http://localhost:8000/api/search?query=${encodeURIComponent(query)}`);
      if (!res.ok) throw new Error("Search failed");
      const data = await res.json();
      setJobs(data);
    } catch (err: any) {
      setError(err.message || "An error occurred");
    } finally {
      setLoading(false);
    }
  };

  const handleApply = async (job: Job) => {
    setApplyingTo(job.url);
    try {
      const res = await fetch("http://localhost:8000/api/apply/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_url: job.url,
          job_title: job.title,
          company: job.company
        })
      });
      const data = await res.json();
      alert(`Smart Apply Router triggered: ${data.method} method selected!`);
      // Proceed with method specific UI later
    } catch (err) {
      console.error(err);
      alert("Application router failed.");
    } finally {
      setApplyingTo(null);
    }
  };

  return (
    <div className="w-full">
      {/* Search Bar */}
      <form onSubmit={handleSearch} className="relative max-w-3xl mx-auto mb-10 group">
        <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
          <Search className="h-5 w-5 text-gray-400 group-focus-within:text-primary-500 transition-colors" />
        </div>
        <input
          type="text"
          className="block w-full pl-12 pr-32 py-4 bg-card-bg border border-card-border rounded-2xl text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-transparent shadow-xl transition-all"
          placeholder="Search jobs e.g., 'Founding Engineer', 'AI Operations'..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button
          type="submit"
          disabled={loading}
          className="absolute inset-y-2 right-2 flex items-center px-6 bg-primary-600 hover:bg-primary-500 text-white rounded-xl font-medium transition-colors disabled:opacity-50"
        >
          {loading ? "Searching..." : "Search"}
        </button>
      </form>

      {error && <div className="text-red-400 text-center mb-8">{error}</div>}

      {/* Results */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-2">
        {jobs.map((job, idx) => (
          <div key={idx} className="bg-card-bg border border-card-border rounded-2xl p-6 hover:border-primary-500/50 transition-all hover:shadow-lg hover:shadow-primary-500/10 group flex flex-col justify-between">
            <div>
              <div className="flex justify-between items-start mb-4">
                <h3 className="text-lg font-bold text-white group-hover:text-primary-400 transition-colors line-clamp-1">{job.title}</h3>
                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-800 text-gray-300 whitespace-nowrap ml-3">
                  {job.source}
                </span>
              </div>
              
              <div className="space-y-2 text-sm text-gray-400 mb-6">
                <div className="flex items-center gap-2">
                  <Building2 className="w-4 h-4" />
                  <span>{job.company}</span>
                </div>
                {job.location && (
                  <div className="flex items-center gap-2">
                    <MapPin className="w-4 h-4" />
                    <span>{job.location}</span>
                  </div>
                )}
                {job.type && (
                  <div className="flex items-center gap-2">
                    <Briefcase className="w-4 h-4" />
                    <span className="capitalize">{job.type.replace('_', ' ')}</span>
                  </div>
                )}
              </div>
            </div>

            <div className="flex items-center justify-between pt-4 border-t border-card-border/50">
              <a href={job.url} target="_blank" rel="noreferrer" className="text-sm font-medium text-gray-400 hover:text-white flex items-center gap-1 transition-colors">
                View Posting <ChevronRight className="w-4 h-4" />
              </a>
              <button 
                onClick={() => handleApply(job)}
                disabled={applyingTo === job.url}
                className="flex items-center gap-2 px-4 py-2 bg-white/5 hover:bg-white/10 text-white rounded-lg text-sm font-medium transition-colors"
              >
                {applyingTo === job.url ? (
                  "Analyzing..."
                ) : (
                  <>
                    <Send className="w-4 h-4" /> Smart Apply
                  </>
                )}
              </button>
            </div>
          </div>
        ))}
      </div>
      
      {jobs.length === 0 && !loading && !error && (
        <div className="text-center py-20 text-gray-500">
          <Zap className="w-12 h-12 mx-auto mb-4 opacity-20" />
          <p>No jobs found. Try adjusting your search.</p>
        </div>
      )}
    </div>
  );
}
