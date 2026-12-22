// rt geom.txt jobs.txt out.txt iters : negotiated path search on a 0.1 mm grid with per-net width, layer cost and bend cost
#include <bits/stdc++.h>
using namespace std;
const double X0=50,Y0=40,G=0.1; const int W=1241,H=821,N=W*H;
typedef pair<double,double> P;
struct Near{float d1=9,d2=9;int n1=-1,n2=-1;};
static vector<Near> nr[2]; static vector<float> hole1; static vector<int> zone[2];
vector<string> nn; 
inline int id(int x,int y){return y*W+x;}
void put(int l,int i,int n,float d){Near&q=nr[l][i]; if(n==q.n1){q.d1=min(q.d1,d);return;} if(d<q.d1){q.d2=q.d1;q.n2=q.n1;q.d1=d;q.n1=n;} else if(d<q.d2){q.d2=d;q.n2=n;}}
double sd(double px,double py,P a,P b){double dx=b.first-a.first,dy=b.second-a.second,L=dx*dx+dy*dy,t=L?((px-a.first)*dx+(py-a.second)*dy)/L:0;t=max(0.,min(1.,t));return hypot(px-a.first-t*dx,py-a.second-t*dy);}
bool in(const vector<P>&q,double x,double y){bool c=false;for(size_t i=0,j=q.size()-1;i<q.size();j=i++)if((q[i].second>y)!=(q[j].second>y)&&x<(q[j].first-q[i].first)*(y-q[i].second)/(q[j].second-q[i].second)+q[i].first)c=!c;return c;}
template<class F>void box(double a,double b,double c,double d,double m,F f){int x0=max(0,(int)floor((a-m-X0)/G)),x1=min(W-1,(int)ceil((c+m-X0)/G)),y0=max(0,(int)floor((b-m-Y0)/G)),y1=min(H-1,(int)ceil((d+m-Y0)/G));for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++)f(x,y,X0+x*G,Y0+y*G);}
void capsule(int l,int n,P a,P b,double r,double extra){box(min(a.first,b.first),min(a.second,b.second),max(a.first,b.first),max(a.second,b.second),r+1.0+extra,[&](int x,int y,double X,double Y){double d=sd(X,Y,a,b)-r-extra;if(d<1.0)put(l,id(x,y),n,d);});}
struct Pad{int n;string ref;double x,y;int lay;int th;vector<P> poly[2];};
struct Job{string net,mode;int n;double w,wmin,cF,cB,via,bend;vector<int> pads;double marg;
 vector<vector<int>> paths; };
const double CL=0.183;
int main(int c,char**v){
 for(int l=0;l<2;l++){nr[l].resize(N);zone[l].assign(N,-1);}
 hole1.assign(N,9);vector<int> holen(N,-1);
 vector<Pad> pads; map<string,int> netid; vector<array<double,5>> oldvia; struct Seg{int n,l;P a,b;double r;};vector<Seg> segs;
 {ifstream f(v[1]);string s;while(getline(f,s)){istringstream i(s);string k;i>>k;
  if(k=="PAD"){Pad p;int q;i>>q>>p.n>>p.ref>>p.x>>p.y>>p.lay>>p.th;pads.push_back(p);}
  else if(k=="POLY"){int q,n,l,m;i>>q>>n>>l>>m;vector<P>a(m);double x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;for(auto&t:a){i>>t.first>>t.second;x0=min(x0,t.first);x1=max(x1,t.first);y0=min(y0,t.second);y1=max(y1,t.second);}
   pads[q].poly[l]=a;box(x0,y0,x1,y1,1.0,[&](int x,int y,double X,double Y){double d=1e9;for(int j=0;j<m;j++)d=min(d,sd(X,Y,a[j],a[(j+1)%m]));if(in(a,X,Y))d=-d;if(d<1.0)put(l,id(x,y),n,d);});}
  else if(k=="HOLE"){int n,p;double a,b,e,g,r;i>>n>>a>>b>>e>>g>>r>>p;double ex=(p?0.33:0.254)-CL; for(int l=0;l<2;l++)capsule(l,n,{a,b},{e,g},r,ex);
    box(min(a,e),min(b,g),max(a,e),max(b,g),r+1.0,[&](int x,int y,double X,double Y){float d=sd(X,Y,{a,b},{e,g})-r;if(d<hole1[id(x,y)]){hole1[id(x,y)]=d;holen[id(x,y)]=n;}});}
  else if(k=="VIA"){int n;double x,y,r,h;i>>n>>x>>y>>r>>h;for(int l=0;l<2;l++)capsule(l,n,{x,y},{x,y},max(r,h+0.15),0);oldvia.push_back({(double)n,x,y,r,h});
    box(x,y,x,y,h+1.0,[&](int a,int b,double X,double Y){float d=hypot(X-x,Y-y)-h;if(d<hole1[id(a,b)]){hole1[id(a,b)]=d;holen[id(a,b)]=n;}});}
  else if(k=="SEG"){int n,l;double a,b,e,g,r;i>>n>>l>>a>>b>>e>>g>>r;capsule(l,n,{a,b},{e,g},r,0);segs.push_back({n,l,{a,b},{e,g},r});}
  else if(k=="ZONE"){int n,l,m;i>>n>>l>>m;vector<P>a(m);double x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;for(auto&t:a){i>>t.first>>t.second;x0=min(x0,t.first);x1=max(x1,t.first);y0=min(y0,t.second);y1=max(y1,t.second);}
    // scanline fill
    int ya=max(0,(int)ceil((y0-Y0)/G)),yb=min(H-1,(int)floor((y1-Y0)/G));for(int y=ya;y<=yb;y++){double Y=Y0+y*G+1e-6;vector<double> xs;for(int j=0,p=m-1;j<m;p=j++)if((a[j].second>Y)!=(a[p].second>Y))xs.push_back((a[p].first-a[j].first)*(Y-a[j].second)/(a[p].second-a[j].second)+a[j].first);sort(xs.begin(),xs.end());for(size_t j=0;j+1<xs.size();j+=2)for(int x=max(0,(int)ceil((xs[j]-X0)/G));x<=min(W-1,(int)floor((xs[j+1]-X0)/G));x++)zone[l][id(x,y)]=n;}}
  else if(k=="NET"){int n;string s2;i>>n>>s2;netid[s2]=n;if((int)nn.size()<=n)nn.resize(n+1);nn[n]=s2;}
 }}
 int GND=netid["GND"]; set<int> hv; for(auto&k:netid){string s=k.first;auto e=[&](string t){return s.size()>=t.size()&&s.substr(s.size()-t.size())==t;};if(e("VIN")||e("VOUT")||e("OUT_CAP")||e("VS_A")||e("VS_B")||e("VS_L")||e("VIN_PORT")||e("VOUT_PORT"))hv.insert(k.second);}
 // regional extra cost  "COST l x0 y0 x1 y1 f"; blocks via f>=99
 vector<float> reg[2];for(auto&r:reg)r.assign(N,1);
 set<int> soft; map<int,vector<uint8_t>> guide; // GUIDE net l halfwidth x y x y ... : off-guide cells cost more
 vector<Job> jobs;{ifstream f(v[2]);string s;while(getline(f,s)){if(s.empty()||s[0]=='#')continue;istringstream i(s);string k;i>>k;if(k=="COST"){int l;double a,b,e,g,q;i>>l>>a>>b>>e>>g>>q;box(a,b,e,g,0,[&](int x,int y,double,double){reg[l][id(x,y)]*=q;});}
   else if(k=="GUIDE"||k=="SOFT"){string nm;int l;double hw,x,y;i>>nm>>l>>hw;int q=netid.at(nm);if(k=="SOFT")soft.insert(q);auto&gd=guide[q];if(gd.empty())gd.assign(2*N,0);vector<P> p;while(i>>x>>y)p.push_back({x,y});for(size_t a=0;a+1<p.size();a++)box(min(p[a].first,p[a+1].first),min(p[a].second,p[a+1].second),max(p[a].first,p[a+1].first),max(p[a].second,p[a+1].second),hw,[&](int X,int Y,double u,double v2){if(sd(u,v2,p[a],p[a+1])<=hw)gd[l*N+id(X,Y)]=1;});}
   else if(k=="JOB"){Job j;i>>j.net>>j.mode>>j.w>>j.wmin>>j.cF>>j.cB>>j.via>>j.bend>>j.marg;string r;if(!netid.count(j.net)){cerr<<"no net "<<j.net<<"\n";return 1;}j.n=netid[j.net];set<string> want;while(i>>r)want.insert(r);
     for(int q=0;q<(int)pads.size();q++)if(pads[q].n==j.n&&(want.empty()||want.count(pads[q].ref)))j.pads.push_back(q);if(j.pads.size())jobs.push_back(j);}}}
 const double OPEN2=c>6?atof(v[6]):1.35; double OPEN=1; int refine=0;
 int seed=c>5?atoi(v[5]):0; if(seed){mt19937 mt(seed);for(size_t a=0;a<jobs.size();a++){size_t b=min(jobs.size()-1,a+mt()%12);if(jobs[a].mode==jobs[b].mode)swap(jobs[a],jobs[b]);}}
 const double HW[5]={0.1,0.15,0.25,0.3,0.4}; // half-width classes
 vector<uint8_t> occ[2][5]; for(auto&a:occ)for(auto&q:a)q.assign(N,0); vector<uint8_t> occV(N,0); vector<float> hist[2];for(auto&h:hist)h.assign(N,0);
 auto cls=[&](double hw){int k=0;while(k<4&&HW[k+1]<=hw+1e-6)k++;return k;};
 // disc offsets
 map<int,vector<pair<int,int>>> discs;auto disc=[&](double r)->vector<pair<int,int>>&{int k=lround(r*1000);auto&d=discs[k];if(d.empty())for(int y=-20;y<=20;y++)for(int x=-20;x<=20;x++)if(hypot(x,y)*G<r-1e-6)d.push_back({x,y});return d;};
 // state = l*N + cell ; path = list of states ; width class per state stored alongside
 struct Route{vector<int> st;vector<int8_t> wc;}; vector<vector<Route>> R(jobs.size());
 struct Stamp{set<int> s;};
 auto stamp=[&](int j,int sg){ // union of halos of the job
   static vector<uint32_t> mk; static uint32_t tick=0; if(mk.empty())mk.assign(N,0);
   for(int l=0;l<2;l++)for(int k=0;k<5;k++){tick++;for(auto&r:R[j])for(size_t i=0;i<r.st.size();i++){bool via=(i&&r.st[i]/N!=r.st[i-1]/N)||(i+1<r.st.size()&&r.st[i]/N!=r.st[i+1]/N)||r.wc[i]==9;if(r.st[i]/N!=l&&r.wc[i]!=9)continue;double h=via?0.3:HW[r.wc[i]];int cx=r.st[i]%N%W,cy=r.st[i]%N/W;for(auto&d:disc(h+HW[k]+CL)){int x=cx+d.first,y=cy+d.second;if(x<0||y<0||x>=W||y>=H)continue;int q=id(x,y);if(mk[q]!=tick){mk[q]=tick;occ[l][k][q]+=sg;}}}}
   tick++;for(auto&r:R[j])for(size_t i=0;i<r.st.size();i++){bool via=(i&&r.st[i]/N!=r.st[i-1]/N)||(i+1<r.st.size()&&r.st[i]/N!=r.st[i+1]/N)||r.wc[i]==9;double h=via?0.5:HW[r.wc[i]]+0.3+CL-0.0;if(via)h=0.8;int cx=r.st[i]%N%W,cy=r.st[i]%N/W;for(auto&d:disc(h)){int x=cx+d.first,y=cy+d.second;if(x<0||y<0||x>=W||y>=H)continue;int q=id(x,y);if(mk[q]!=tick){mk[q]=tick;occV[q]+=sg;}}}
 };
 auto sig=[&](Job&J){string k=J.net+"|"+J.mode;for(int q:J.pads)k+="|"+pads[q].ref;return k;};
 bool warm=false; if(c>7){ifstream f(v[7]);string l;map<string,vector<Route>> m;while(getline(f,l)){istringstream i(l);string k;i>>k;int n;while(i>>n){Route r;for(int q=0;q<n;q++){int a,b;i>>a>>b;r.st.push_back(a);r.wc.push_back(b);}m[k].push_back(r);}}
   int hit=0;for(int j=0;j<(int)jobs.size();j++){auto t=m.find(sig(jobs[j]));if(t!=m.end()){R[j]=t->second;hit++;}} for(int j=0;j<(int)jobs.size();j++)if(R[j].size())stamp(j,1); cerr<<"warm "<<hit<<"\n";warm=true;}
 vector<float> g(2*N*1);vector<int> par(2*N);vector<uint32_t> seen(2*N,0),done(2*N,0);vector<int8_t> dir(2*N);uint32_t tk=0;
 const int DX[8]={1,1,0,-1,-1,-1,0,1},DY[8]={0,1,1,1,0,-1,-1,-1};
 int iters=atoi(v[4]);double pres=0.6; vector<string> fail;
 vector<int> tgt(2*N,-1);
 string cbest;int bestbad=1e9,bestit=0; vector<vector<Route>> best;
 const double P0=c>8?atof(v[8]):4; if(warm){pres=P0;OPEN=OPEN2;}
 for(int it=warm?1:0;it<iters;it++,pres=refine?400:min(pres*(seed%2?1.5:1.35),200.)){
  int bad=0;double len=0;int nv=0;fail.clear();
  for(int ji=0;ji<(int)jobs.size();ji++){Job&J=jobs[ji];
   // remove all jobs of same net from occupancy while routing
   for(int k=0;k<(int)jobs.size();k++)if(jobs[k].n==J.n&&R[k].size())stamp(k,-1);
   if(!refine&&it>3&&!(it>14&&(it%5==0))){bool conf=R[ji].empty()||R[ji].size()+(J.mode!="DROP"&&J.mode!="ZONE")<J.pads.size();
     for(auto&r:R[ji])for(size_t i=0;i<r.st.size()&&!conf;i++){if(r.wc[i]==9)conf|=occV[r.st[i]%N]>0;else conf|=occ[r.st[i]/N][r.wc[i]][r.st[i]%N]>0; if(i&&r.st[i]/N!=r.st[i-1]/N)conf|=occV[r.st[i]%N]>0;}
     if(!conf){for(int k=0;k<(int)jobs.size();k++)if(jobs[k].n==J.n&&R[k].size())stamp(k,1);continue;}}
   R[ji].clear();
   auto D=[&](int l,int i)->double{Near&q=nr[l][i];return (q.n1==J.n?q.d2:q.d1)-CL;};
   double gpen=soft.count(J.n)?1.7:5; const uint8_t* gd=guide.count(J.n)?guide[J.n].data():nullptr; bool okj=true; vector<int> nv0; auto coll=[&](Route&r){for(size_t i=0;i<r.st.size();i++)if(r.wc[i]==9||(i&&r.st[i]/N!=r.st[i-1]/N))nv0.push_back(r.st[i]%N);};
   for(int k=0;k<(int)jobs.size();k++)if(jobs[k].n==J.n)for(auto&r:R[k])coll(r);
   auto near=[&](int i){int z=0;for(int q:nv0){if(q==i)return 2;if(hypot(q%W-i%W,q/W-i/W)*G<0.75)z=1;}return z;};
   // static hole check for vias
   auto viaok=[&](int i){int x=i%W,y=i/W;if(D(0,i)<0.3-1e-4||D(1,i)<0.3-1e-4)return false;double hh=hole1[i]-0.15;if(hh<(holen[i]==J.n?0.16:0.5))return false;
     for(int l=0;l<2;l++)if(nr[l][i].n1==J.n&&nr[l][i].d1<0.32&&l==0)return false; // no via in or touching own SMD pad
     return x>9&&y>9&&x<W-11&&y<H-10&&near(i)!=1;};
   vector<vector<int>> tree; // cells per connected group: group0 grows
   auto padcells=[&](int q){vector<int> r;Pad&p=pads[q];for(int l=0;l<2;l++)if(p.lay>>l&1){double x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;for(auto&t:p.poly[l]){x0=min(x0,t.first);x1=max(x1,t.first);y0=min(y0,t.second);y1=max(y1,t.second);}box(x0,y0,x1,y1,0,[&](int x,int y,double X,double Y){if(!in(p.poly[l],X,Y))return;double d=1e9;int m=p.poly[l].size();for(int j=0;j<m;j++)d=min(d,sd(X,Y,p.poly[l][j],p.poly[l][(j+1)%m]));if(d>=min(0.1,min(x1-x0,y1-y0)*0.3))r.push_back(l*N+id(x,y));});}return r;};
   vector<int> src; vector<char> dn(J.pads.size(),0); int left;
   bool drop=J.mode=="DROP", zn=J.mode=="ZONE"; // DROP: reach any via spot (B plane); ZONE: every pad must reach own zone fill
   set<int> srcset;
   auto add=[&](int s){if(srcset.insert(s).second)src.push_back(s);};
   if(!drop&&!zn){int s=0;for(int q=0;q<(int)J.pads.size();q++)for(auto&t:segs)if(t.n==J.n){Pad&p=pads[J.pads[q]];if((p.lay>>t.l&1)&&p.poly[t.l].size()&&(in(p.poly[t.l],t.a.first,t.a.second)||in(p.poly[t.l],t.b.first,t.b.second)))s=q;}
    for(int c2:padcells(J.pads[s]))add(c2);dn[s]=1;
    for(auto&t:segs)if(t.n==J.n){int m=max(1,(int)ceil(hypot(t.a.first-t.b.first,t.a.second-t.b.second)/G));for(int q=0;q<=m;q++)add(t.l*N+id(lround((t.a.first+(t.b.first-t.a.first)*q/m-X0)/G),lround((t.a.second+(t.b.second-t.a.second)*q/m-Y0)/G)));} }
   if(zn)for(int l=0;l<2;l++)for(int i=0;i<N;i++)if(zone[l][i]==J.n&&D(l,i)>=J.wmin/2)add(l*N+i);
   left=0;for(char q:dn)left+=!q;
   while(left){
     if(drop){src.clear();srcset.clear();int q=0;while(dn[q])q++;for(int c2:padcells(J.pads[q]))add(c2);dn[q]=1;}
     tk++; vector<int> tc; double hx0=1e9,hy0=1e9,hx1=-1e9,hy1=-1e9;
     if(!drop)for(size_t q=0;q<J.pads.size();q++)if(!dn[q]){for(int c2:padcells(J.pads[q])){tgt[c2]=q;tc.push_back(c2);}Pad&p=pads[J.pads[q]];hx0=min(hx0,(p.x-X0)/G);hx1=max(hx1,(p.x-X0)/G);hy0=min(hy0,(p.y-Y0)/G);hy1=max(hy1,(p.y-Y0)/G);}
     auto h=[&](int s){if(drop)return 0.;int x=s%N%W,y=s%N/W;double dx=max(0.,max(hx0-x,x-hx1)),dy=max(0.,max(hy0-y,y-hy1));dx=max(0.,dx-5);dy=max(0.,dy-5);return (max(dx,dy)+0.414*min(dx,dy))*min(J.cF,J.cB)*0.98;};
     priority_queue<pair<float,int>,vector<pair<float,int>>,greater<pair<float,int>>> Q;
     for(int s:src){g[s]=0;par[s]=-1;dir[s]=-1;seen[s]=tk;Q.push({(float)h(s),s});}
     int endS=-1;bool endvia=false;
     auto wcAt=[&](int l,int i)->int{double d=min(D(l,i),J.w/2+1e-4)+1e-4;if(d<J.wmin/2)return -1;return cls(d);};
     while(!Q.empty()){auto [fv,s]=Q.top();Q.pop();if(done[s]==tk)continue;done[s]=tk;int l=s/N,i=s%N,x=i%W,y=i/W;
      if(!drop&&tgt[s]>=0){endS=s;break;}
      if(drop){bool own=false;if(viaok(i)&&occV[i]==0){endS=s;endvia=true;break;} (void)own;}
      for(int d=0;d<8;d++){int nx=x+DX[d],ny=y+DY[d];if(nx<6||ny<6||nx>=W-8||ny>=H-7)continue;int ni=id(nx,ny),ns=l*N+ni;if(done[ns]==tk)continue;int k=wcAt(l,ni);if(k<0)continue;
       double step=(d&1)?1.414:1,cst=(l?J.cB:J.cF)*reg[l][ni];if(reg[l][ni]>=90)continue;int zz=zone[l][ni];if(zz>=0&&zz!=J.n&&hv.count(zz))cst*=l?3:5;
       if(gd&&!gd[ns])cst*=gpen; if(!occ[l][4][ni]&&D(l,ni)>0.45)cst*=OPEN; cst*=1+0.8*(1-HW[k]*2/ max(J.w,0.2)>0?1-HW[k]*2/max(J.w,0.2):0);
       if(J.marg>0){double q=D(l,ni);if(q<J.marg)cst*=1.3;}
       double ng=g[s]+step*cst*(1+hist[l][ni])+ (occ[l][k][ni]?pres*step*3*occ[l][k][ni]:0);
       if(dir[s]>=0){int dd=abs(dir[s]-d);dd=min(dd,8-dd);if(dd>2)continue;if(dd==1)ng+=J.bend;if(dd==2)ng+=J.bend*4;}
       if(seen[ns]!=tk||ng<g[ns]-1e-5){seen[ns]=tk;g[ns]=ng;par[ns]=s;dir[ns]=d;Q.push({(float)(ng+h(ns)),ns});}}
      if(viaok(i)){int ns=(1-l)*N+i;if(done[ns]!=tk&&wcAt(1-l,i)>=0&&reg[1-l][i]<90){double ng=g[s]+J.via*(1+hist[0][i]+hist[1][i])+(occV[i]?pres*12*occV[i]:0);if(seen[ns]!=tk||ng<g[ns]-1e-5){seen[ns]=tk;g[ns]=ng;par[ns]=s;dir[ns]=dir[s];Q.push({(float)(ng+h(ns)),ns});}}}
     }
     int hit=endS>=0&&!drop?tgt[endS]:-1; for(int t:tc)tgt[t]=-1;
     if(endS<0){okj=false;string m=J.net+" ->";for(size_t q=0;q<dn.size();q++)if(!dn[q]||drop&&0)m+=" "+pads[J.pads[q]].ref;if(drop)m+=" drop";fail.push_back(m);if(drop){left=0;for(char q:dn)left+=!q;continue;}break;}
     Route r;int s=endS; // walk in to the pad centre
     vector<int> ch;for(int t=endS;t>=0;t=par[t])ch.push_back(t);
     for(int t:ch){r.st.push_back(t);r.wc.push_back(max(0,wcAt(t/N,t%N)));}
     if(endvia)r.wc[0]=9;
     R[ji].push_back(r);coll(R[ji].back());for(int t:ch)add(t);
     if(hit>=0){dn[hit]=1;for(int c2:padcells(J.pads[hit]))add(c2);}
     left=0;for(char q:dn)left+=!q; if(left&&drop)continue;
   }
   if(!okj)bad+=100;
   for(int k=0;k<(int)jobs.size();k++)if(jobs[k].n==J.n&&R[k].size())stamp(k,1);
  }
  // conflicts
  int conf=0;set<string> cn;ostringstream cp;for(int ji=0;ji<(int)jobs.size();ji++){for(int k=0;k<(int)jobs.size();k++)if(jobs[k].n==jobs[ji].n)stamp(k,-1);
   for(auto&r:R[ji])for(size_t i=0;i<r.st.size();i++){int l=r.st[i]/N,q=r.st[i]%N;bool via=i&&l!=r.st[i-1]/N;bool c2=r.wc[i]==9?occV[q]>0:occ[l][r.wc[i]][q]>0;if(via&&occV[q])c2=true,hist[1-l][q]+=0.3;if(c2){conf++;if(conf%4==1||i==0)cp<<"  "<<jobs[ji].net<<" L"<<l<<" "<<X0+(q%W)*G<<","<<Y0+(q/W)*G<<"\n";hist[l][q]+=0.35;cn.insert(jobs[ji].net);}if(via)nv++;len+=G;}
   for(int k=0;k<(int)jobs.size();k++)if(jobs[k].n==jobs[ji].n)stamp(k,1);}
  bad+=conf; if(bad<bestbad){cbest=cp.str();bestbad=bad;best=R;bestit=it;}
  cerr<<"it "<<it<<" conflicts "<<conf<<" fails "<<fail.size()<<" vias "<<nv<<" len "<<(int)len;if(cn.size()&&cn.size()<9)for(auto&s:cn)cerr<<" "<<s;cerr<<"\n";
  if(refine){if(conf>0||fail.size()||refine++>7||clock()/CLOCKS_PER_SEC>70)break; best=R;bestbad=0;pres=400;continue;}
  if(!conf&&it>1&&fail.empty()){refine=1;OPEN=OPEN2;pres=400;for(auto&h2:hist)fill(h2.begin(),h2.end(),0.f);continue;}
  if(it-bestit>8||clock()/CLOCKS_PER_SEC>50)break;
 }
 R=best;cerr<<cbest;for(auto&s:fail)cerr<<"FAIL "<<s<<"\n";
 {ofstream f(string(v[3])+".st");for(int j=0;j<(int)jobs.size();j++){f<<sig(jobs[j]);for(auto&r:R[j]){f<<" "<<r.st.size();for(size_t q=0;q<r.st.size();q++)f<<" "<<r.st[q]<<" "<<(int)r.wc[q];}f<<"\n";}}
 ofstream o(v[3]);const double* hw=HW;
 for(int ji=0;ji<(int)jobs.size();ji++)for(auto&r:R[ji]){int m=r.st.size();auto xy=[&](int i){char b[64];int q=r.st[i]%N;snprintf(b,64,"%.4f %.4f",X0+(q%W)*G,Y0+(q/W)*G);return string(b);};
   for(int i=0;i<m;i++)if(r.wc[i]==9)o<<"V "<<jobs[ji].net<<" "<<xy(i)<<"\n";
   int a=0;for(int i=1;i<m;i++){int la=r.st[i-1]/N,lb=r.st[i]/N;if(la!=lb){o<<"V "<<jobs[ji].net<<" "<<xy(i)<<"\n";a=i;continue;}
     bool end=i+1==m||r.st[i+1]/N!=lb||r.st[i+1]-r.st[i]!=r.st[i]-r.st[i-1];
     auto wcl=[&](int k){return (int)(r.wc[k]==9?cls(jobs[ji].w/2):r.wc[k]);};
     bool wch=!end&&min(wcl(i),wcl(i+1))!=min(wcl(i-1),wcl(i));
     if(end||wch){int k=9;for(int q=a;q<=i;q++)k=min(k,wcl(q));o<<"S "<<jobs[ji].net<<" "<<lb<<" "<<xy(a)<<" "<<xy(i)<<" "<<2*hw[k]<<"\n";a=i;}}}
}
