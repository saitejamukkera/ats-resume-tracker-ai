"use client";

import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { Loader2, Maximize2, X } from "lucide-react";
import { api } from "../../lib/api";
import type { UserProfile } from "../../types/dtos";
import { useToast } from "../../context/ToastContext";
import ApiKeySettings from "./ApiKeySettings";

type SettingsSection = "personal" | "education" | "ai-provider" | "resume-templates";

const SETTINGS_SECTIONS: Array<{ id: SettingsSection; label: string }> = [
  { id: "personal", label: "Personal Information" },
  { id: "education", label: "Education" },
  { id: "ai-provider", label: "AI Provider & API Key" },
  { id: "resume-templates", label: "Base Resume Templates" },
];

const fadeInUp = {
  hidden: { opacity: 0, y: 20 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.5 } },
};

const staggerContainer = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: { staggerChildren: 0.08 },
  },
};

const SUGGESTED_SKILLS = [
  "Java", "Python", "JavaScript", "TypeScript", "Go", "Rust", "C++", "C#", "Ruby", "PHP",
  "Scala", "Kotlin", "Swift", "SQL", "R", "Dart", "Elixir", "Haskell", "Perl", "Lua",
  "Groovy", "Objective-C", "Spring Boot", "Spring", "Spring Security", "Spring MVC",
  "Spring Data", "Hibernate", "Maven", "Gradle", "JPA", "JDBC", "JUnit", "Mockito",
  "Testcontainers", "Lombok", "Flyway", "Node.js", "Express.js", "Next.js", "NestJS",
  "Deno", "Bun", "React", "Angular", "Vue.js", "Svelte", "Redux", "Redux Toolkit",
  "TailwindCSS", "Bootstrap", "HTML5", "CSS3", "Sass", "Webpack", "Vite", "Django",
  "Flask", "FastAPI", "Pandas", "NumPy", "PyTorch", "TensorFlow", "scikit-learn",
  "Celery", "SQLAlchemy", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Elasticsearch",
  "DynamoDB", "Cassandra", "Oracle", "SQLite", "Neo4j", "CouchDB", "MariaDB", "AWS",
  "GCP", "Azure", "EC2", "S3", "RDS", "Lambda", "CloudWatch", "API Gateway", "SQS",
  "SNS", "CloudFront", "ECS", "EKS", "Fargate", "Docker", "Kubernetes", "Terraform",
  "Ansible", "Helm", "Vagrant", "Nginx", "Caddy", "Apache", "GitHub Actions", "Jenkins",
  "CircleCI", "Travis CI", "Bamboo", "GitLab CI", "Azure DevOps", "Argo CD", "SonarQube",
  "Kafka", "RabbitMQ", "Amazon SQS", "ActiveMQ", "NATS", "Pulsar", "Splunk", "Grafana",
  "DataDog", "Prometheus", "OpenTelemetry", "New Relic", "AppDynamics", "ELK Stack",
  "Kibana", "Logstash", "Jaeger", "Log4j", "REST", "GraphQL", "gRPC", "Microservices",
  "OAuth2", "OAuth", "JWT", "Swagger", "OpenAPI", "Resilience4j", "WireMock", "Git",
  "GitHub", "GitLab", "Bitbucket", "OpenAI", "Gemini", "Claude", "LangChain",
  "Hugging Face", "React Native", "Flutter", "Vercel", "Heroku", "Netlify"
];

export default function SettingsPage() {
  const toast = useToast();
  const [profile, setProfile] = useState<UserProfile>({
    fullName: "",
    address: "",
    phone: "",
    email: "",
    linkedinUrl: "",
    portfolioUrl: "",
    githubUrl: "",
    masterSubjects: "",
    mastersDegree: "",
    mastersGpa: "",
  });

  const [resumeAContent, setResumeAContent] = useState("");
  const [resumeBContent, setResumeBContent] = useState("");
  const [activeResumeTab, setActiveResumeTab] = useState<"A" | "B">("A");
  const [activeSection, setActiveSection] = useState<SettingsSection>("personal");

  const [tags, setTags] = useState<string[]>([]);
  const [skillInput, setSkillInput] = useState("");
  const [isOpen, setIsOpen] = useState(false);

  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const load = async () => {
      try {
        const data = await api.profile.get();
        if (data) {
          setProfile(current => ({ ...current, ...data }));
          setTags(data.skills?.split(",").map(s => s.trim()).filter(Boolean) ?? []);
        }
      } catch {
        /* not set yet */
      }

      try {
        const resumes = await api.resumes.getBaseResumes();
        for (const r of resumes) {
          if (r.name === "Base Resume A") setResumeAContent(r.content || "");
          if (r.name === "Base Resume B") setResumeBContent(r.content || "");
        }
      } catch {
        /* backend down */
      }
    };
    load();
  }, []);

  const handleSaveAll = async () => {
    if (!resumeAContent.trim()) {
      toast.error("Base Resume A (No Icons) is required.");
      return;
    }

    setSaving(true);

    try {
      const savePromises: Promise<unknown>[] = [
        api.profile.save({ ...profile, skills: tags.join(", ") }),
        api.resumes.uploadBaseResume({
          name: "Base Resume A",
          content: resumeAContent,
          hasIcons: false,
        }),
      ];

      if (resumeBContent.trim()) {
        savePromises.push(
          api.resumes.uploadBaseResume({
            name: "Base Resume B",
            content: resumeBContent,
            hasIcons: true,
          }),
        );
      }

      await Promise.all(savePromises);

      toast.success("Settings saved.");
    } catch {
      toast.error("Couldn’t save settings. Check your connection and try again.");
    } finally {
      setSaving(false);
    }
  };

  const updateProfile = (field: keyof UserProfile, value: string) => {
    setProfile((prev) => ({ ...prev, [field]: value }));
  };

  const activeResumeContent = activeResumeTab === "A" ? resumeAContent : resumeBContent;
  const resumeLineCount = Math.max(6, activeResumeContent.split("\n").length);

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={staggerContainer}
      className="settings-screen"
    >
      <motion.div variants={fadeInUp} className="settings-header">
        <h1 className="page-title">Settings</h1>
        <p className="page-description">
          Manage your profile, API keys, and resume templates.
        </p>
      </motion.div>

      <div className="settings-layout">
        <nav aria-label="Settings sections" className="settings-nav">
          <ul>
            {SETTINGS_SECTIONS.map(({ id, label }) => (
              <li key={id}>
                <a
                  id={`settings-tab-${id}`}
                  href={`#settings-panel-${id}`}
                  aria-current={activeSection === id ? "location" : undefined}
                  className={activeSection === id ? "active" : ""}
                  onClick={() => setActiveSection(id)}
                >
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="settings-content">
          <motion.section
            variants={fadeInUp}
            id="settings-panel-personal"
            tabIndex={-1}
            aria-labelledby="settings-tab-personal"
            className="settings-section"
          >
              <div className="settings-section-heading">
                <h2>Personal Information</h2>
              </div>

              <div className="settings-profile-grid">
                {[
                  {
                    label: "Full Name",
                    field: "fullName" as const,
                    placeholder: "John Doe",
                    type: "text",
                  },
                  {
                    label: "Email",
                    field: "email" as const,
                    placeholder: "john.doe@example.com",
                    type: "email",
                  },
                  {
                    label: "Phone",
                    field: "phone" as const,
                    placeholder: "(xxx) xxx-xxxx",
                    type: "text",
                  },
                  {
                    label: "LinkedIn Profile",
                    field: "linkedinUrl" as const,
                    placeholder: "https://linkedin.com/in/...",
                    type: "url",
                  },
                  {
                    label: "GitHub Profile",
                    field: "githubUrl" as const,
                    placeholder: "https://github.com/...",
                    type: "url",
                  },
                  {
                    label: "Address",
                    field: "address" as const,
                    placeholder: "City, State",
                    type: "text",
                  },
                  {
                    label: "Portfolio URL",
                    field: "portfolioUrl" as const,
                    placeholder: "https://yourportfolio.com",
                    type: "url",
                  },
                ].map((item) => (
                  <div key={item.field}>
                    <label htmlFor={`profile-${item.field}`} className="field-label">
                      {item.label}
                    </label>
                    <input
                      id={`profile-${item.field}`}
                      name={item.field}
                      autoComplete={item.field === "fullName" ? "name" : item.field === "phone" ? "tel" : item.field === "email" ? "email" : item.field === "address" ? "street-address" : "url"}
                      type={item.type}
                      className="field"
                      placeholder={item.placeholder}
                      value={profile[item.field] || ""}
                      onChange={(e) => updateProfile(item.field, e.target.value)}
                    />
                  </div>
                ))}
              </div>
          </motion.section>

          <motion.section
            variants={fadeInUp}
            id="settings-panel-education"
            tabIndex={-1}
            aria-labelledby="settings-tab-education"
            className="settings-education"
          >
            <h2>Education</h2>

            <div className="settings-education-grid">
              <div>
                <label htmlFor="masters-degree" className="field-label">
                  Degree
                </label>
                <input
                  id="masters-degree"
                  name="masters-degree"
                  autoComplete="off"
                  type="text"
                  className="field"
                  placeholder="Master of Science in Computer Science"
                  value={profile.mastersDegree}
                  onChange={(e) =>
                    updateProfile("mastersDegree", e.target.value)
                  }
                />
              </div>
              <div>
                <label htmlFor="masters-gpa" className="field-label">
                  GPA
                </label>
                <input
                  id="masters-gpa"
                  name="masters-gpa"
                  inputMode="decimal"
                  autoComplete="off"
                  type="text"
                  className="field"
                  placeholder="4.0"
                  value={profile.mastersGpa}
                  onChange={(e) => updateProfile("mastersGpa", e.target.value)}
                />
              </div>
            </div>

            <div>
              <label htmlFor="masters-subjects" className="field-label">
                Key Subjects (comma separated)
              </label>
              <textarea
                id="masters-subjects"
                name="masters-subjects"
                autoComplete="off"
                className="field"
                placeholder="For example: Advanced Algorithms, Machine Learning, Cloud Computing…"
                value={profile.masterSubjects}
                onChange={(e) =>
                  updateProfile("masterSubjects", e.target.value)
                }
              />
            </div>

            <div className="space-y-2 pt-4 border-t border-gray-200/60 dark:border-gray-800/60">
              <label className="text-xs font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
                My Skills
              </label>

              {/* Selected Tags Display */}
              <div className="flex flex-wrap gap-1.5 mb-2">
                {tags.map((tag) => (
                  <span
                    key={tag}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold bg-primary-50/80 dark:bg-primary-950/20 text-primary-700 dark:text-primary-300 border border-primary-100 dark:border-primary-900/30 transition-all hover:scale-[1.02]"
                  >
                    {tag}
                    <button
                      type="button"
                      aria-label={`Remove ${tag}`}
                      onClick={() => setTags(tags.filter((t) => t !== tag))}
                      className="hover:bg-primary-100 dark:hover:bg-primary-900/50 rounded-full p-0.5 transition-colors"
                    >
                      <X size={12} />
                    </button>
                  </span>
                ))}
                {tags.length === 0 && (
                  <p className="text-sm text-text-secondary">Add your first skill below.</p>
                )}
              </div>

              {/* Tag Autocomplete Input */}
              <div className="relative">
                <input
                  type="text"
                  className="w-full px-4 py-2.5 rounded-xl border border-gray-200/60 dark:border-gray-700/60 bg-white dark:bg-zinc-800 text-[13px] text-gray-900 dark:text-white placeholder:text-gray-400 focus:border-primary-500 focus:outline-none focus:ring-2 focus:ring-primary-500/20 transition-all"
                  placeholder="Type a skill (e.g. ReactJS, Kubernetes) and press Enter or select below..."
                  value={skillInput}
                  onChange={(e) => {
                    setSkillInput(e.target.value);
                    setIsOpen(true);
                  }}
                  onFocus={() => setIsOpen(true)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      if (skillInput.trim()) {
                        const match = SUGGESTED_SKILLS.find(
                          (s) => s.toLowerCase() === skillInput.trim().toLowerCase()
                        );
                        const tagToAdd = match || skillInput.trim();
                        if (!tags.includes(tagToAdd)) {
                          setTags([...tags, tagToAdd]);
                        }
                        setSkillInput("");
                        setIsOpen(false);
                      }
                    }
                  }}
                />

                {/* Suggestions Dropdown */}
                {isOpen && skillInput.trim() && (
                  <>
                    {/* Backdrop to close dropdown on click outside */}
                    <div className="fixed inset-0 z-10" onClick={() => setIsOpen(false)} />

                    <div className="absolute left-0 right-0 mt-1 max-h-56 overflow-y-auto z-20 bg-white dark:bg-zinc-900 border border-gray-200 dark:border-gray-700 rounded-xl shadow-lg shadow-gray-200/20 dark:shadow-black/30 py-1.5 scrollbar-thin">
                      {SUGGESTED_SKILLS.filter(
                        (s) =>
                          s.toLowerCase().includes(skillInput.toLowerCase()) &&
                          !tags.includes(s)
                      )
                        .slice(0, 8)
                        .map((suggestion) => (
                          <button
                            key={suggestion}
                            type="button"
                            className="w-full text-left px-4 py-2 text-xs font-semibold text-gray-700 dark:text-gray-300 hover:bg-primary-50 dark:hover:bg-primary-950/20 hover:text-primary-600 dark:hover:text-primary-400 transition-colors"
                            onClick={() => {
                              if (!tags.includes(suggestion)) {
                                setTags([...tags, suggestion]);
                              }
                              setSkillInput("");
                              setIsOpen(false);
                            }}
                          >
                            {suggestion}
                          </button>
                        ))}

                      {SUGGESTED_SKILLS.filter((s) => s.toLowerCase() === skillInput.toLowerCase()).length === 0 && (
                        <button
                          type="button"
                          className="w-full text-left px-4 py-2 text-xs font-bold text-primary-600 dark:text-primary-400 bg-primary-50/20 dark:bg-primary-950/5 hover:bg-primary-50 dark:hover:bg-primary-950/10 transition-colors"
                          onClick={() => {
                            if (!tags.includes(skillInput.trim())) {
                              setTags([...tags, skillInput.trim()]);
                            }
                            setSkillInput("");
                            setIsOpen(false);
                          }}
                        >
                          Add custom skill &quot;{skillInput.trim()}&quot;
                        </button>
                      )}
                    </div>
                  </>
                )}
              </div>

              <p className="text-[11px] text-gray-400 dark:text-gray-500 mt-1">
                These skills act as an authorized whitelist. Missing skills required by a Job Description will only be woven into your experience section if listed here or present in your base resume.
              </p>
            </div>
          </motion.section>

          <section
            id="settings-panel-ai-provider"
            tabIndex={-1}
            aria-labelledby="settings-tab-ai-provider"
          >
            <ApiKeySettings />
          </section>

          <motion.section
            variants={fadeInUp}
            id="settings-panel-resume-templates"
            tabIndex={-1}
            aria-labelledby="settings-tab-resume-templates"
            className="settings-resume-section"
          >
              <h2>Base Resume Templates</h2>
              <div className="settings-resume-tabs">
                <button
                  type="button"
                  onClick={() => setActiveResumeTab("A")}
                  className={`${
                    activeResumeTab === "A"
                      ? "border-primary-600 text-primary-600"
                      : "border-transparent text-text-muted hover:text-text-primary"
                  }`}
                >
                  Resume A (No Icons)
                </button>
                <button
                  type="button"
                  onClick={() => setActiveResumeTab("B")}
                  className={`${
                    activeResumeTab === "B"
                      ? "border-primary-600 text-primary-600"
                      : "border-transparent text-text-muted hover:text-text-primary"
                  }`}
                >
                  Resume B (Icons) — Optional
                </button>
              </div>

              <div className="settings-resume-editor">
                <div aria-hidden="true">
                  {Array.from({ length: resumeLineCount }, (_, index) => <span key={index}>{index + 1}</span>)}
                </div>
                <Maximize2 size={15} aria-hidden="true" />
                {activeResumeTab === "A" ? (
              <textarea
                aria-label="Resume A LaTeX template"
                placeholder={
                  "\\documentclass[a4paper,10pt]{article}\n\\usepackage[left=1in, right=1in, top=1in, bottom=1in]{geometry}\n\\title{My Resume}\n\\begin{document}\n\\maketitle\n\\section{Experience}\n...\n\\end{document}"
                }
                value={resumeAContent}
                onChange={(e) => setResumeAContent(e.target.value)}
              />
          ) : (
              <textarea
                aria-label="Resume B LaTeX template"
                placeholder={
                  "\\documentclass[a4paper,10pt]{article}\n\\usepackage{fontawesome5}\n\\usepackage[left=1in, right=1in, top=1in, bottom=1in]{geometry}\n\\title{My Resume}\n\\begin{document}\n\\maketitle\n\\section{Experience}\n...\n\\end{document}"
                }
                value={resumeBContent}
                onChange={(e) => setResumeBContent(e.target.value)}
              />
                )}
              </div>
          </motion.section>

          <motion.div
            variants={fadeInUp}
            className="settings-save-bar"
          >
            <button
              onClick={handleSaveAll}
              disabled={saving || !resumeAContent.trim()}
              className="button-primary disabled:cursor-not-allowed disabled:opacity-50"
            >
              {saving ? (
                <Loader2 size={16} className="animate-spin" />
              ) : null}
              {saving ? "Saving Settings…" : "Save All Configurations"}
            </button>
          </motion.div>
        </div>
      </div>
    </motion.div>
  );
}
