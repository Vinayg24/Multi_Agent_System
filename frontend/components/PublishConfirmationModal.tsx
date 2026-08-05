"use client"

import { useEffect } from "react"
import * as Dialog from "@radix-ui/react-dialog"
import { motion, AnimatePresence } from "framer-motion"
import { Check, Calendar, Globe, X } from "lucide-react"
import confetti from "canvas-confetti"

interface PublishConfirmationModalProps {
  isOpen: boolean
  onClose: () => void
  platform: string
  content: string
  scheduledFor?: string | null
  variantNumber?: number
}

const platformColors: Record<string, { bg: string; text: string; primary: string }> = {
  linkedin: { bg: "bg-[#0A66C2]/10", text: "text-[#0A66C2]", primary: "#0A66C2" },
  instagram: { bg: "bg-[#E1306C]/10", text: "text-[#E1306C]", primary: "#E1306C" },
  facebook: { bg: "bg-[#1877F2]/10", text: "text-[#1877F2]", primary: "#1877F2" },
  twitter: { bg: "bg-[#1DA1F2]/10", text: "text-[#1DA1F2]", primary: "#1DA1F2" },
}

export default function PublishConfirmationModal({
  isOpen,
  onClose,
  platform,
  content,
  scheduledFor,
  variantNumber = 1,
}: PublishConfirmationModalProps) {
  const normalizedPlatform = platform?.toLowerCase() || "linkedin"
  const colors = platformColors[normalizedPlatform] || { bg: "bg-primary/10", text: "text-primary", primary: "#1E4D8C" }

  useEffect(() => {
    if (isOpen) {
      // Trigger confetti
      confetti({
        particleCount: 120,
        spread: 80,
        origin: { y: 0.6 },
        colors: [colors.primary, "#10B981", "#3B82F6", "#F59E0B"],
      })
    }
  }, [isOpen, colors.primary])

  const formatDate = (dateStr?: string | null) => {
    if (!dateStr) return "Immediate Release"
    try {
      const date = new Date(dateStr)
      return date.toLocaleString("en-US", {
        weekday: "short",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        hour12: true,
      })
    } catch {
      return dateStr
    }
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <Dialog.Root open={isOpen} onOpenChange={(open) => !open && onClose()}>
          <Dialog.Portal forceMount>
            {/* Overlay */}
            <Dialog.Overlay asChild>
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50"
              />
            </Dialog.Overlay>

            {/* Content Container */}
            <Dialog.Content asChild>
              <div className="fixed inset-0 flex items-center justify-center p-4 z-50">
                <motion.div
                  initial={{ opacity: 0, scale: 0.95, y: 15 }}
                  animate={{ opacity: 1, scale: 1, y: 0 }}
                  exit={{ opacity: 0, scale: 0.95, y: 15 }}
                  transition={{ type: "spring", duration: 0.5 }}
                  className="bg-white w-full max-w-lg rounded-2xl shadow-xl border border-border overflow-hidden relative"
                >
                  {/* Close button */}
                  <Dialog.Close asChild>
                    <button
                      onClick={onClose}
                      className="absolute top-4 right-4 text-slate-400 hover:text-slate-600 transition-colors p-1 rounded-lg hover:bg-slate-100 min-h-[36px]"
                    >
                      <X className="w-5 h-5" />
                    </button>
                  </Dialog.Close>

                  {/* Header/Celebration Area */}
                  <div className="p-8 text-center flex flex-col items-center border-b border-slate-50 bg-gradient-to-b from-emerald-50/30 to-white">
                    {/* Checkmark Circle with pulsing ring */}
                    <div className="relative mb-6">
                      <motion.div
                        initial={{ scale: 0 }}
                        animate={{ scale: [1, 1.2, 1] }}
                        transition={{ delay: 0.1, duration: 0.5 }}
                        className="w-16 h-16 bg-success rounded-full flex items-center justify-center text-white shadow-lg shadow-emerald-500/20 z-10 relative"
                      >
                        <Check className="w-8 h-8 stroke-[3]" />
                      </motion.div>
                      <span className="absolute inset-0 rounded-full bg-success/20 animate-ping opacity-75 pointer-events-none" />
                    </div>

                    <h2 className="text-2xl font-bold text-navy mb-2">
                      Post Approved & Queued!
                    </h2>
                    <p className="text-sm text-muted max-w-sm">
                      Your social media content has been approved and scheduled for automated publishing.
                    </p>
                  </div>

                  {/* Post details details */}
                  <div className="p-8 space-y-6">
                    <div className="grid grid-cols-2 gap-4">
                      {/* Platform */}
                      <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                        <div className={`p-2 rounded-lg ${colors.bg} ${colors.text}`}>
                          <Globe className="w-5 h-5" />
                        </div>
                        <div>
                          <p className="text-[10px] text-muted font-semibold uppercase tracking-wider">
                            Platform
                          </p>
                          <p className="text-sm font-semibold capitalize text-slate-800">
                            {platform}
                          </p>
                        </div>
                      </div>

                      {/* Scheduled Time */}
                      <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                        <div className="p-2 rounded-lg bg-purple-50 text-purple-600">
                          <Calendar className="w-5 h-5" />
                        </div>
                        <div>
                          <p className="text-[10px] text-muted font-semibold uppercase tracking-wider">
                            Scheduled
                          </p>
                          <p className="text-sm font-semibold text-slate-800 line-clamp-1">
                            {formatDate(scheduledFor)}
                          </p>
                        </div>
                      </div>
                    </div>

                    {/* Variant Selected */}
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-xs font-semibold text-muted uppercase tracking-wider">
                          Selected Variant {variantNumber}
                        </span>
                        <span className="text-xs text-slate-400">
                          {content?.length || 0} characters
                        </span>
                      </div>
                      <div className="bg-slate-50 border border-slate-100 rounded-xl p-4 text-sm text-slate-700 max-h-36 overflow-y-auto italic line-clamp-4">
                        "{content}"
                      </div>
                    </div>

                    {/* Action buttons */}
                    <div className="flex gap-3 pt-2">
                      <button
                        onClick={onClose}
                        className="flex-1 py-3 px-6 rounded-xl font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 hover:shadow transition-all duration-200 min-h-[44px]"
                      >
                        Keep Reviewing
                      </button>
                      <button
                        onClick={() => {
                          onClose()
                          window.location.href = "/approvals"
                        }}
                        className="flex-1 py-3 px-6 rounded-xl font-semibold text-white bg-primary hover:bg-[#153a6d] hover:shadow-lg transition-all duration-200 min-h-[44px]"
                      >
                        Go to Approvals
                      </button>
                    </div>
                  </div>
                </motion.div>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      )}
    </AnimatePresence>
  )
}
