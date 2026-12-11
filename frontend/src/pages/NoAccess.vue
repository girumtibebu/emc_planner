<template>
  <div class="flex h-full flex-col items-center justify-center gap-3 p-8 text-center">
    <h1 class="text-lg font-semibold text-ink-gray-9">No access to this planner</h1>
    <p class="max-w-sm text-sm text-ink-gray-6">Your roles do not include the {{ $route.query.planner === 'commercial' ? 'commercial' : 'technical' }} planner. Ask your System Manager for the role if you need it.</p>
    <a href="/app" class="rounded bg-surface-gray-2 px-3 py-1.5 text-sm text-ink-gray-8 hover:bg-surface-gray-3">Back to Desk</a>
  </div>
</template>
