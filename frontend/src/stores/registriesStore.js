import { ref } from 'vue';
import { defineStore } from 'pinia';
import { apiRequest } from '../api/client';

export const useRegistriesStore = defineStore('registries', () => {
  const registries = ref([]);
  const loading = ref(false);

  function reset() {
    registries.value = [];
  }

  async function loadRegistries() {
    loading.value = true;
    try {
      const result = await apiRequest('/registries');
      registries.value = result?.data?.registries || [];
      return registries.value;
    } finally {
      loading.value = false;
    }
  }

  return {
    registries,
    loading,
    reset,
    loadRegistries,
  };
});

export async function createRegistry(payload) {
  return apiRequest('/registries', {
    method: 'POST',
    body: payload,
  });
}

export async function updateRegistry(registryId, payload) {
  return apiRequest(`/registries/${encodeURIComponent(registryId)}`, {
    method: 'PUT',
    body: payload,
  });
}

export async function deleteRegistry(registryId) {
  return apiRequest(`/registries/${encodeURIComponent(registryId)}`, {
    method: 'DELETE',
  });
}
