'use client';
import {useState, useRef} from 'react';
const API=process.env.NEXT_PUBLIC_API_URL||'http://localhost:8000';
type Msg={role:'user'|'assistant';text:string;trace?:string[]};
export default function Home(){
 const conversationId=useRef(crypto.randomUUID());
 const [token,setToken]=useState(''),[chat,setChat]=useState<Msg[]>([{role:'assistant',text:'Hi! I’m Genie. Tell me what you would like to eat.'}]);
 const [input,setInput]=useState(''),[cart,setCart]=useState<any>(null),[busy,setBusy]=useState(false),[orderId,setOrderId]=useState('');
 async function getToken(){const r=await fetch(API+'/api/eval/token',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({diet:'veg',allergens:['peanuts'],city:'Hyderabad',budget:500})});const d=await r.json();setToken(d.token);return d.token}
 async function send(){if(!input.trim()||busy)return;const text=input;setInput('');setChat(x=>[...x,{role:'user',text}]);setBusy(true);
  try{let t=token||await getToken();const r=await fetch(API+'/api/genie/chat',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+t},body:JSON.stringify({message:text,conversation_id:conversationId.current})});const d=await r.json();setChat(x=>[...x,{role:'assistant',text:d.reply||d.detail||'Request processed.',trace:d.trace||[]}]);if(d.cart)setCart(d.cart);if(d.order_id)setOrderId(d.order_id);}
  catch(e){setChat(x=>[...x,{role:'assistant',text:'Could not reach Genie. Check that the backend is running.'}]);}finally{setBusy(false)}
 }
 async function refreshCart(){if(!token)return;const r=await fetch(API+'/api/cart',{headers:{Authorization:'Bearer '+token}});setCart(await r.json())}
 return <main style={{maxWidth:1050,margin:'32px auto',padding:16,display:'grid',gridTemplateColumns:'2fr 1fr',gap:18}}>
  <section style={{background:'white',borderRadius:16,padding:22,minHeight:650,display:'flex',flexDirection:'column'}}>
   <h1 style={{marginTop:0}}>🥡 Twiggy Genie</h1><p style={{color:'#666'}}>AI-powered food ordering demo · Hyderabad · vegetarian · no peanuts</p>
   <div style={{flex:1,overflowY:'auto'}}>{chat.map((m,i)=><div key={i} style={{margin:'14px 0',padding:12,borderRadius:12,background:m.role==='user'?'#e8f1ff':'#f1f1f1'}}><b>{m.role==='user'?'You':'Genie'}</b><p style={{whiteSpace:'pre-wrap'}}>{m.text}</p>{m.trace?.map((t,j)=><small key={j} style={{display:'block',color:'#555'}}>⚙ {t}</small>)}</div>)}</div>
   <div style={{display:'flex',gap:8}}><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="e.g. Find spicy veg food under ₹300" style={{flex:1,padding:13,border:'1px solid #ccc',borderRadius:10}}/><button disabled={busy} onClick={send} style={{padding:'0 20px'}}>Send</button></div>
   <small style={{color:'#777',marginTop:8}}>Demo profile is created automatically. Confirm orders only after reviewing the cart.</small>
  </section>
  <aside style={{background:'white',borderRadius:16,padding:22,height:'fit-content'}}><h2>Live cart</h2><button onClick={refreshCart}>Refresh cart</button>{cart?.items?.length?cart.items.map((x:any)=><p key={x.dish_id}>{x.name} × {x.quantity} — ₹{x.price*x.quantity}</p>):<p style={{color:'#777'}}>Your cart is empty.</p>}<hr/><b>Total: ₹{cart?.total??0}</b>{orderId&&<p>Order: {orderId}</p>}</aside>
 </main>
}
