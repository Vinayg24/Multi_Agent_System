"use client"

import { useState } from "react"
import DashboardLayout from "@/components/DashboardLayout"
import * as Dialog from "@radix-ui/react-dialog"
import { CheckCircle, Plus, Server, Database, Activity, Cpu } from "lucide-react"
import toast from "react-hot-toast"

export default function AdminPage() {
  const [showAddTenantModal, setShowAddTenantModal] = useState(false)
  const [newTenant, setNewTenant] = useState({ name: "", email: "", plan: "basic" })

  const handleAddTenant = () => {
    if (!newTenant.name || !newTenant.email) {
      toast.error("Please fill in all fields")
      return
    }
    toast.success("Tenant added successfully")
    setShowAddTenantModal(false)
    setNewTenant({ name: "", email: "", plan: "basic" })
  }

  const tenants = [
    { id: 1, name: "Apollo Hospitals", plan: "Enterprise", posts: 156, status: "Active" },
    { id: 2, name: "City Medical Center", plan: "Basic", posts: 42, status: "Active" },
  ]

  const healthChecks = [
    { name: "API Server", status: "Healthy", responseTime: "45ms", icon: Server },
    { name: "Database", status: "Healthy", responseTime: "12ms", icon: Database },
    { name: "Redis", status: "Healthy", responseTime: "3ms", icon: Activity },
    { name: "Celery Workers", status: "Healthy", responseTime: "8ms", icon: Cpu },
  ]

  return (
    <DashboardLayout>
      <div className="space-y-8">
        {/* Page title */}
        <h1 className="text-[22px] font-bold text-[#0F2044]">Admin Panel</h1>

        {/* System health cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {healthChecks.map((check) => {
            return (
              <div key={check.name} className="bg-white rounded-xl p-6 shadow-sm border border-[#E2E8F0]">
                <div className="flex items-center gap-3 mb-2">
                  <div className="relative">
                    <div className="w-2 h-2 bg-success rounded-full animate-pulse" />
                    <div className="absolute inset-0 w-2 h-2 bg-success rounded-full animate-ping opacity-75" />
                  </div>
                  <span className="text-sm font-bold text-slate-800">{check.name}</span>
                </div>
                <div className="flex items-center justify-between mt-3">
                  <span className="text-sm text-[#16A34A] font-medium">{check.status}</span>
                  <span className="text-xs text-[#64748B]">{check.responseTime}</span>
                </div>
              </div>
            )
          })}
        </div>

        {/* Tenant management */}
        <div className="bg-white rounded-xl shadow-sm overflow-hidden border border-[#E2E8F0]">
          <div className="p-6 pb-4">
            <div className="flex items-center justify-between">
              <h2 className="text-[22px] font-bold text-[#0F2044]">Tenant Management</h2>
              <button
                onClick={() => setShowAddTenantModal(true)}
                className="flex items-center gap-2 px-5 py-2.5 bg-blue text-white rounded-lg text-sm font-medium hover:bg-navy transition-all duration-200 min-h-[40px]"
              >
                <Plus className="w-4 h-4" />
                Add Tenant
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="bg-page-bg border-b border-[#E2E8F0]">
                  <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Name</th>
                  <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Plan</th>
                  <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Posts</th>
                  <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Status</th>
                  <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Actions</th>
                </tr>
              </thead>
              <tbody>
                {tenants.map((tenant) => (
                  <tr key={tenant.id} className="border-b border-[#E2E8F0] hover:bg-page-bg transition-colors">
                    <td className="px-6 py-4 text-sm text-slate-700">{tenant.name}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{tenant.plan}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{tenant.posts}</td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center gap-2 px-3 py-1 bg-green-100 text-green-800 rounded-full text-xs font-medium">
                        <CheckCircle className="w-3 h-3" />
                        {tenant.status}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <button className="text-sm text-blue hover:text-navy transition-colors">
                        Manage
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Add Tenant Modal */}
        {showAddTenantModal && (
          <Dialog.Root open={showAddTenantModal} onOpenChange={setShowAddTenantModal}>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50" />
              <Dialog.Content className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 bg-white rounded-xl shadow-lg p-6 max-w-md z-50 border border-[#E2E8F0]">
                <Dialog.Title className="text-[22px] font-bold text-[#0F2044] mb-4">Add New Tenant</Dialog.Title>
                <div className="space-y-4 mt-4">
                  <div className="space-y-2">
                    <label className="text-sm font-medium text-slate-700">Tenant Name</label>
                    <input
                      type="text"
                      value={newTenant.name}
                      onChange={(e) => setNewTenant({ ...newTenant, name: e.target.value })}
                      placeholder="Hospital Name"
                      className="w-full h-11 px-4 border border-border rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200"
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm font-medium text-slate-700">Email</label>
                    <input
                      type="email"
                      value={newTenant.email}
                      onChange={(e) => setNewTenant({ ...newTenant, email: e.target.value })}
                      placeholder="admin@hospital.com"
                      className="w-full h-11 px-4 border border-border rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200"
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm font-medium text-slate-700">Plan</label>
                    <select
                      value={newTenant.plan}
                      onChange={(e) => setNewTenant({ ...newTenant, plan: e.target.value })}
                      className="w-full h-11 px-4 border border-border rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200"
                    >
                      <option value="basic">Basic</option>
                      <option value="pro">Pro</option>
                      <option value="enterprise">Enterprise</option>
                    </select>
                  </div>
                </div>
                <div className="flex gap-3 mt-6">
                  <Dialog.Close asChild>
                    <button className="flex-1 px-4 py-2 border border-border rounded-lg text-slate-700 hover:bg-page-bg transition-colors">
                      Cancel
                    </button>
                  </Dialog.Close>
                  <button
                    onClick={handleAddTenant}
                    className="flex-1 px-4 py-2 bg-blue text-white rounded-lg hover:bg-navy transition-all duration-200"
                  >
                    Add Tenant
                  </button>
                </div>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        )}
      </div>
    </DashboardLayout>
  )
}
