"use strict";
// 跨模块共享状态：字段一次列全，页面私有数据（如板块/个股的临时对象）不放这里。
export const state = {
  page:"market", symbol:null, level:"daily", filterLevel:"daily", layers:["ladder"],
  sector:null, sectorSub:null, sectorSort:"rs", sectorDesc:true,
  stockSort:null, stockDesc:true, query:"", navQuery:"", expression:null,
  columns:[], rows:[], allCount:0,
  levels:[], scanner:null, sectorData:null,
  navRows:undefined, chartPreset:null,
  levelLabels:null, buyPointLabels:null,
  request:0, detailRequest:0, scroll:{}
};