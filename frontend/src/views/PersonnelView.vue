<template>
  <div class="page">
    <div style="display:flex;justify-content:space-between;align-items:center;padding:16px">
      <h2 style="margin:0">人员管理</h2>
      <el-button type="primary" @click="openDialog()">添加人员</el-button>
    </div>
    <el-table :data="list" border stripe style="width:100%">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="姓名" />
      <el-table-column prop="phone" label="手机号" />
      <el-table-column prop="created_at" label="创建时间" width="180" />
      <el-table-column label="操作" width="160">
        <template #default="{ row }">
          <el-button size="small" @click="openDialog(row)">编辑</el-button>
          <el-button size="small" type="danger" @click="handleDelete(row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑人员' : '添加人员'" width="400px">
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="80px">
        <el-form-item label="姓名"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="手机号"><el-input v-model="form.phone" /></el-form-item>
        <el-form-item label="头像URL"><el-input v-model="form.avatar" placeholder="可选" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from "element-plus";
import { personnelApi, type Personnel } from "../api";

const list = ref<Personnel[]>([]);
const dialogVisible = ref(false);
const editingId = ref<number | null>(null);
const formRef = ref<FormInstance>();
const form = ref({ name: "", phone: "", avatar: "" });

const formRules: FormRules = {
  name: [{ required: true, message: "请输入姓名", trigger: "blur" }],
  phone: [
    { required: true, message: "请输入手机号", trigger: "blur" },
    { pattern: /^1[3-9]\d{9}$/, message: "请输入有效手机号", trigger: "blur" },
  ],
};

async function loadList() {
  list.value = await personnelApi.list();
}

function openDialog(row?: Personnel) {
  editingId.value = row ? row.id : null;
  form.value = row ? { name: row.name, phone: row.phone, avatar: row.avatar } : { name: "", phone: "", avatar: "" };
  dialogVisible.value = true;
}

async function handleSave() {
  const valid = await formRef.value?.validate().catch(() => false);
  if (!valid) return;

  try {
    if (editingId.value) {
      await personnelApi.update(editingId.value, form.value);
      ElMessage.success("已更新");
    } else {
      await personnelApi.create(form.value);
      ElMessage.success("已添加");
    }
    dialogVisible.value = false;
    loadList();
  } catch (_e) {
    // error toast handled by axios interceptor
  }
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm("确定删除？", "提示", { type: "warning" });
  await personnelApi.delete(id);
  ElMessage.success("已删除");
  loadList();
}

onMounted(loadList);
</script>

<style scoped>
.page { padding: 16px; }
</style>
