/** The seed data (src/data/seed/*.json) bundled into the game. */
import asns from '../data/seed/asns.json';
import inventory from '../data/seed/inventory.json';
import npcs from '../data/seed/npcs.json';
import orders from '../data/seed/orders.json';
import products from '../data/seed/products.json';
import suppliers from '../data/seed/suppliers.json';
import { toAsn, toInventory, toNpcSeed, toOrder, toProduct, toSupplier } from '../domain/mappers';
import type { WarehouseDataset } from '../domain/types';

type Raw = Record<string, unknown>;

export function loadSeedDataset(): WarehouseDataset {
  return {
    products: (products as Raw[]).map(toProduct),
    inventory: (inventory as Raw[]).map(toInventory),
    asns: (asns as Raw[]).map(toAsn),
    orders: (orders as Raw[]).map(toOrder),
    suppliers: (suppliers as Raw[]).map(toSupplier),
    npcs: (npcs as Raw[]).map(toNpcSeed),
  };
}
